from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from .models import Address, Cart, CartItem, Category, Delivery, Order, OrderItem, Product, User


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, validators=[validate_password])

    class Meta:
        model = User
        fields = ["id", "email", "password", "first_name", "last_name", "phone"]

    def create(self, validated_data):
        return User.objects.create_user(**validated_data)


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "email", "first_name", "last_name", "phone", "role"]
        read_only_fields = ["id", "email", "role"]


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "name", "slug", "description", "is_active"]


class ProductSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    in_stock = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            "id", "category", "category_name", "name", "slug", "description",
            "image_url", "price_xof", "weight_kg", "stock_quantity", "in_stock",
            "is_active", "is_popular",
        ]
        read_only_fields = ["id", "category_name"]

    def get_in_stock(self, instance):
        return instance.stock_quantity > 0


class AddressSerializer(serializers.ModelSerializer):
    class Meta:
        model = Address
        fields = [
            "id", "label", "recipient_name", "phone", "neighborhood",
            "details", "is_default", "created_at",
        ]
        read_only_fields = ["id", "created_at"]


class CartItemSerializer(serializers.ModelSerializer):
    product = ProductSerializer(read_only=True)
    product_id = serializers.PrimaryKeyRelatedField(
        source="product",
        queryset=Product.objects.filter(is_active=True),
        write_only=True,
    )
    subtotal_xof = serializers.IntegerField(read_only=True)

    class Meta:
        model = CartItem
        fields = ["id", "product", "product_id", "quantity", "subtotal_xof"]
        read_only_fields = ["id"]

    def validate(self, attrs):
        product = attrs.get("product", getattr(self.instance, "product", None))
        quantity = attrs.get("quantity", getattr(self.instance, "quantity", None))
        if product and quantity and quantity > product.stock_quantity:
            raise serializers.ValidationError({"quantity": "La quantité dépasse le stock disponible."})
        return attrs


class CartSerializer(serializers.ModelSerializer):
    items = CartItemSerializer(many=True, read_only=True)

    class Meta:
        model = Cart
        fields = ["id", "items", "updated_at"]


class OrderItemSerializer(serializers.ModelSerializer):
    subtotal_xof = serializers.IntegerField(read_only=True)

    class Meta:
        model = OrderItem
        fields = ["id", "product", "product_name", "unit_price_xof", "quantity", "subtotal_xof"]


class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)

    class Meta:
        model = Order
        fields = [
            "id", "status", "payment_method", "payment_status", "subtotal_xof",
            "delivery_fee_xof", "total_xof", "recipient_name", "phone",
            "neighborhood", "delivery_details", "items", "created_at",
        ]
        read_only_fields = fields


class CreateOrderSerializer(serializers.Serializer):
    address_id = serializers.IntegerField()
    payment_method = serializers.ChoiceField(choices=Order.PaymentMethod.choices)


class DeliverySerializer(serializers.ModelSerializer):
    order = OrderSerializer(read_only=True)

    class Meta:
        model = Delivery
        fields = ["id", "order", "issue", "updated_at"]
