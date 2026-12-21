from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .forms import UserChangeForm, UserCreationForm
from .models import Address, Cart, CartItem, Category, Delivery, Order, OrderItem, Product, User
from .services import change_order_status


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    form = UserChangeForm
    add_form = UserCreationForm
    ordering = ["email"]
    list_display = ["email", "first_name", "last_name", "phone", "role", "is_staff"]
    search_fields = ["email", "first_name", "last_name", "phone"]
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Informations personnelles", {"fields": ("first_name", "last_name", "phone", "role")}),
        ("Permissions", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Dates", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (None, {"classes": ("wide",), "fields": ("email", "password1", "password2", "role")}),
    )


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ["name", "category", "price_xof", "stock_quantity", "is_active", "is_popular"]
    list_filter = ["category", "is_active", "is_popular"]
    search_fields = ["name", "description"]
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    prepopulated_fields = {"slug": ("name",)}


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ["product", "product_name", "unit_price_xof", "quantity"]


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ["id", "user", "status", "payment_method", "payment_status", "total_xof", "created_at"]
    list_filter = ["status", "payment_method", "payment_status", "created_at"]
    search_fields = ["user__email", "phone", "neighborhood"]
    inlines = [OrderItemInline]
    readonly_fields = ["user", "subtotal_xof", "delivery_fee_xof", "total_xof", "created_at"]

    def save_model(self, request, obj, form, change):
        requested_status = obj.status
        if change and "status" in form.changed_data:
            original = Order.objects.get(pk=obj.pk)
            obj.status = original.status
            super().save_model(request, obj, form, change)
            change_order_status(obj.pk, requested_status)
            obj.refresh_from_db()
            return
        super().save_model(request, obj, form, change)


@admin.register(Delivery)
class DeliveryAdmin(admin.ModelAdmin):
    list_display = ["order", "deliverer", "updated_at"]
    list_filter = ["updated_at"]
    search_fields = ["order__id", "deliverer__email"]


admin.site.register(Address)
admin.site.register(Cart)
admin.site.register(CartItem)
