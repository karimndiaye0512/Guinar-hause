from rest_framework.test import APITestCase

from .models import Address, Cart, CartItem, Category, Order, Product, User
from .services import change_order_status


class OrderApiTests(APITestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            email="client@example.com",
            password="Secure-test-pass-782!",
        )
        self.category = Category.objects.create(name="Poulets vivants", slug="poulets-vivants")
        self.product = Product.objects.create(
            category=self.category,
            name="Poulet fermier",
            slug="poulet-fermier",
            price_xof=5000,
            stock_quantity=3,
        )
        self.address = Address.objects.create(
            user=self.customer,
            recipient_name="Awa Ndiaye",
            phone="+221770000000",
            neighborhood="Dakar",
        )
        cart = Cart.objects.create(user=self.customer)
        CartItem.objects.create(cart=cart, product=self.product, quantity=2)
        self.client.force_authenticate(self.customer)

    def test_order_uses_server_prices_and_decreases_stock(self):
        response = self.client.post(
            "/api/orders/",
            {"address_id": self.address.id, "payment_method": "cash_on_delivery"},
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["subtotal_xof"], 10000)
        self.assertEqual(response.data["total_xof"], 11000)
        self.assertEqual(response.data["payment_status"], Order.PaymentStatus.PENDING)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 1)
        self.assertFalse(CartItem.objects.filter(cart__user=self.customer).exists())

    def test_order_rejects_insufficient_stock_without_creating_order(self):
        CartItem.objects.filter(cart__user=self.customer).update(quantity=4)

        response = self.client.post(
            "/api/orders/",
            {"address_id": self.address.id, "payment_method": "cash_on_delivery"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(Order.objects.exists())
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 3)

    def test_customer_cannot_read_another_customers_order(self):
        order = Order.objects.create(
            user=User.objects.create_user(email="other@example.com", password="Secure-test-pass-782!"),
            payment_method=Order.PaymentMethod.CASH,
            subtotal_xof=5000,
            delivery_fee_xof=1000,
            total_xof=6000,
            recipient_name="Other client",
            phone="770000001",
            neighborhood="Dakar",
        )

        response = self.client.get(f"/api/orders/{order.id}/")

        self.assertEqual(response.status_code, 404)

    def test_cancelling_order_restores_reserved_stock_once(self):
        response = self.client.post(
            "/api/orders/",
            {"address_id": self.address.id, "payment_method": "cash_on_delivery"},
            format="json",
        )
        order_id = response.data["id"]

        change_order_status(order_id, Order.Status.CANCELLED)
        change_order_status(order_id, Order.Status.CANCELLED)

        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 3)

    def test_registration_and_email_password_login(self):
        self.client.force_authenticate(user=None)
        registration = self.client.post(
            "/api/auth/register/",
            {
                "email": "new-client@example.com",
                "password": "Another-strong-pass-349!",
                "first_name": "Aminata",
            },
            format="json",
        )

        self.assertEqual(registration.status_code, 201)
        self.assertEqual(registration.data["email"], "new-client@example.com")
        token = self.client.post(
            "/api/auth/token/",
            {"email": "new-client@example.com", "password": "Another-strong-pass-349!"},
            format="json",
        )

        self.assertEqual(token.status_code, 200)
        self.assertIn("access", token.data)
