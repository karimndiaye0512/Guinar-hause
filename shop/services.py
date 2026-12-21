from django.db import transaction
from django.db.models import F
from rest_framework.exceptions import ValidationError

from .models import Order, Product


@transaction.atomic
def change_order_status(order_id, new_status):
    valid_statuses = {value for value, _ in Order.Status.choices}
    if new_status not in valid_statuses:
        raise ValidationError({"status": "Statut de commande invalide."})

    order = Order.objects.select_for_update().get(pk=order_id)
    if order.status == Order.Status.CANCELLED and new_status != Order.Status.CANCELLED:
        raise ValidationError({"status": "Une commande annulée ne peut pas être réactivée."})
    if new_status == Order.Status.CANCELLED and order.status != Order.Status.CANCELLED:
        items = order.items.select_related("product").select_for_update()
        for item in items:
            if item.product_id:
                Product.objects.filter(pk=item.product_id).update(
                    stock_quantity=F("stock_quantity") + item.quantity
                )

    order.status = new_status
    fields = ["status", "updated_at"]
    if new_status == Order.Status.DELIVERED and order.payment_method == Order.PaymentMethod.CASH:
        order.payment_status = Order.PaymentStatus.PAID
        fields.append("payment_status")
    order.save(update_fields=fields)
    return order
