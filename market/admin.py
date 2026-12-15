from django.contrib import admin

from market.models import Product, ProductImage, ProductReview


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 0


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ('title', 'seller', 'price', 'condition', 'status', 'review_status', 'created_at')
    list_filter = ('status', 'review_status', 'condition', 'campus')
    search_fields = ('title', 'description', 'seller__username')
    inlines = [ProductImageInline]


@admin.register(ProductReview)
class ProductReviewAdmin(admin.ModelAdmin):
    list_display = ('order', 'rater', 'ratee', 'score', 'is_anonymous', 'created_at')
    list_filter = ('score', 'is_anonymous')
