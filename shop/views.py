from django.conf import settings
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.generics import CreateAPIView, RetrieveUpdateAPIView
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Address, Cart, CartItem, Category, Delivery, Order, OrderItem, Product, User
from .permissions import ReadOnlyOrStaff
from .serializers import (
    AddressSerializer,
    CartItemSerializer,
    CartSerializer,
    CategorySerializer,
    CreateOrderSerializer,
    DeliverySerializer,
    OrderSerializer,
    ProductSerializer,
    RegisterSerializer,
    UserSerializer,
)
from .services import change_order_status


class RegisterView(CreateAPIView):
    queryset = User.objects.all()
    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny]


class UserProfileView(RetrieveUpdateAPIView):
    serializer_class = UserSerializer

    def get_object(self):
        return self.request.user


class CategoryViewSet(viewsets.ModelViewSet):
    serializer_class = CategorySerializer
    permission_classes = [ReadOnlyOrStaff]
    queryset = Category.objects.all()

    def get_queryset(self):
        queryset = super().get_queryset()
        if not self.request.user.is_staff:
            queryset = queryset.filter(is_active=True)
        return queryset


class ProductViewSet(viewsets.ModelViewSet):
    serializer_class = ProductSerializer
    permission_classes = [ReadOnlyOrStaff]
    queryset = Product.objects.select_related("category").all()

    def get_queryset(self):
        queryset = super().get_queryset()
        if not self.request.user.is_staff:
            queryset = queryset.filter(is_active=True, category__is_active=True)
        category = self.request.query_params.get("category")
        search = self.request.query_params.get("search")
        if category:
            queryset = queryset.filter(category__slug=category)
        if search:
            queryset = queryset.filter(name__icontains=search)
        return queryset


class AddressViewSet(viewsets.ModelViewSet):
    serializer_class = AddressSerializer

    def get_queryset(self):
        return Address.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class CartView(APIView):
    def get(self, request):
        cart, _ = Cart.objects.get_or_create(user=request.user)
        return Response(CartSerializer(cart).data)


class CartItemViewSet(viewsets.ModelViewSet):
    serializer_class = CartItemSerializer

    def get_queryset(self):
        return CartItem.objects.filter(cart__user=self.request.user).select_related(
            "product", "product__category"
        )

    def perform_create(self, serializer):
        cart, _ = Cart.objects.get_or_create(user=self.request.user)
        product = serializer.validated_data["product"]
        quantity = serializer.validated_data["quantity"]
        item, created = CartItem.objects.get_or_create(
            cart=cart,
            product=product,
            defaults={"quantity": quantity},
        )
        if not created:
            new_quantity = item.quantity + quantity
            if new_quantity > product.stock_quantity:
                raise ValidationError({"quantity": "La quantité dépasse le stock disponible."})
            item.quantity = new_quantity
            item.save(update_fields=["quantity"])


class OrderViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = OrderSerializer
    queryset = Order.objects.prefetch_related("items").all()

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.user.is_staff:
            return queryset
        if self.request.user.role == User.Role.DELIVERER:
            return queryset.filter(delivery__deliverer=self.request.user)
        return queryset.filter(user=self.request.user)

    def create(self, request, *args, **kwargs):
        input_serializer = CreateOrderSerializer(data=request.data)
        input_serializer.is_valid(raise_exception=True)
        address = Address.objects.filter(
            pk=input_serializer.validated_data["address_id"],
            user=request.user,
        ).first()
        if address is None:
            raise ValidationError({"address_id": "Adresse introuvable."})

        with transaction.atomic():
            cart, _ = Cart.objects.get_or_create(user=request.user)
            cart_items = list(
                cart.items.select_related("product").select_for_update().order_by("product_id")
            )
            if not cart_items:
                raise ValidationError({"cart": "Votre panier est vide."})
            for item in cart_items:
                product = Product.objects.select_for_update().get(pk=item.product_id)
                if not product.is_active or product.stock_quantity < item.quantity:
                    raise ValidationError(
                        {"stock": f"Stock insuffisant pour « {product.name} »."}
                    )
                item.product = product

            subtotal = sum(item.product.price_xof * item.quantity for item in cart_items)
            delivery_fee = settings.DEFAULT_DELIVERY_FEE_XOF
            payment_method = input_serializer.validated_data["payment_method"]
            order = Order.objects.create(
                user=request.user,
                payment_method=payment_method,
                payment_status=Order.PaymentStatus.PENDING,
                subtotal_xof=subtotal,
                delivery_fee_xof=delivery_fee,
                total_xof=subtotal + delivery_fee,
                recipient_name=address.recipient_name,
                phone=address.phone,
                neighborhood=address.neighborhood,
                delivery_details=address.details,
            )
            for item in cart_items:
                product = item.product
                OrderItem.objects.create(
                    order=order,
                    product=product,
                    product_name=product.name,
                    unit_price_xof=product.price_xof,
                    quantity=item.quantity,
                )
                product.stock_quantity -= item.quantity
                product.save(update_fields=["stock_quantity", "updated_at"])
            cart.items.all().delete()
            Delivery.objects.create(order=order)

        return Response(OrderSerializer(order).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["patch"], permission_classes=[permissions.IsAdminUser])
    def update_status(self, request, pk=None):
        order = change_order_status(self.get_object().pk, request.data.get("status"))
        return Response(OrderSerializer(order).data)


class DeliveryViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = DeliverySerializer

    def get_queryset(self):
        queryset = Delivery.objects.select_related("order", "order__user").prefetch_related("order__items")
        if self.request.user.is_staff:
            return queryset
        return queryset.filter(deliverer=self.request.user)

    @action(detail=True, methods=["patch"])
    def report_issue(self, request, pk=None):
        delivery = self.get_object()
        if not request.user.is_staff and delivery.deliverer_id != request.user.id:
            return Response(status=status.HTTP_403_FORBIDDEN)
        issue = request.data.get("issue", "").strip()
        if not issue:
            raise ValidationError({"issue": "Décrivez le problème rencontré."})
        delivery.issue = issue
        delivery.save(update_fields=["issue", "updated_at"])
        return Response(DeliverySerializer(delivery).data)

    @action(detail=True, methods=["patch"])
    def set_status(self, request, pk=None):
        delivery = self.get_object()
        if not request.user.is_staff and delivery.deliverer_id != request.user.id:
            return Response(status=status.HTTP_403_FORBIDDEN)
        new_status = request.data.get("status")
        allowed = {Order.Status.SHIPPING, Order.Status.DELIVERED}
        if new_status not in allowed:
            raise ValidationError({"status": "Le livreur peut uniquement signaler « en livraison » ou « livrée »."})
        delivery.order.status = new_status
        fields = ["status", "updated_at"]
        if new_status == Order.Status.DELIVERED and delivery.order.payment_method == Order.PaymentMethod.CASH:
            delivery.order.payment_status = Order.PaymentStatus.PAID
            fields.append("payment_status")
        delivery.order.save(update_fields=fields)
        return Response(DeliverySerializer(delivery).data)


class AdminDashboardView(APIView):
    permission_classes = [permissions.IsAdminUser]

    def get(self, request):
        today = timezone.localdate()
        return Response(
            {
                "orders_total": Order.objects.count(),
                "customers_total": User.objects.filter(role=User.Role.CUSTOMER).count(),
                "sales_today_xof": Order.objects.filter(
                    created_at__date=today,
                    status=Order.Status.DELIVERED,
                ).aggregate(total=Sum("total_xof"))["total"] or 0,
                "revenue_xof": Order.objects.filter(
                    status=Order.Status.DELIVERED,
                    payment_status=Order.PaymentStatus.PAID,
                ).aggregate(total=Sum("total_xof"))["total"] or 0,
                "products_available": Product.objects.filter(is_active=True, stock_quantity__gt=0).count(),
                "products_out_of_stock": Product.objects.filter(is_active=True, stock_quantity=0).count(),
                "orders_pending": Order.objects.filter(status=Order.Status.PENDING).count(),
                "deliveries_in_progress": Order.objects.filter(status=Order.Status.SHIPPING).count(),
            }
        )
