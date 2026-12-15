from django.contrib import admin

from lostfound.models import ClaimApplication, ClaimEvidence, ItemImage, LostFoundItem


class ItemImageInline(admin.TabularInline):
    model = ItemImage
    extra = 1


@admin.register(LostFoundItem)
class LostFoundItemAdmin(admin.ModelAdmin):
    list_display = ('title', 'type', 'status', 'review_status', 'campus', 'publisher', 'created_at')
    list_filter = ('type', 'status', 'review_status', 'campus')
    search_fields = ('title', 'description', 'publisher__username')
    inlines = [ItemImageInline]


class ClaimEvidenceInline(admin.TabularInline):
    model = ClaimEvidence
    extra = 0


@admin.register(ClaimApplication)
class ClaimApplicationAdmin(admin.ModelAdmin):
    list_display = ('item', 'applicant', 'status', 'publisher_confirmed', 'claimant_confirmed', 'created_at')
    list_filter = ('status',)
    search_fields = ('item__title', 'applicant__username')
    inlines = [ClaimEvidenceInline]
