from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from accounts.models import LoginRecord, StudentVerification, User, UserBan


@admin.register(User)
class CampusUserAdmin(UserAdmin):
    list_display = ('username', 'nickname', 'student_no', 'campus', 'is_student_verified',
                    'credit_score', 'status', 'is_staff')
    list_filter = ('status', 'is_student_verified', 'campus', 'is_staff')
    search_fields = ('username', 'nickname', 'student_no', 'phone')
    fieldsets = UserAdmin.fieldsets + (
        ('校园信息', {'fields': ('nickname', 'student_no', 'campus', 'college', 'phone',
                             'avatar', 'is_student_verified', 'credit_score', 'status',
                             'banned_until', 'ban_reason')}),
    )


@admin.register(StudentVerification)
class VerificationAdmin(admin.ModelAdmin):
    list_display = ('user', 'real_name', 'student_no', 'status', 'reviewer', 'created_at')
    list_filter = ('status',)
    search_fields = ('user__username', 'real_name', 'student_no')


@admin.register(UserBan)
class UserBanAdmin(admin.ModelAdmin):
    list_display = ('user', 'operator', 'reason', 'start_at', 'end_at', 'is_active')
    list_filter = ('is_active',)


@admin.register(LoginRecord)
class LoginRecordAdmin(admin.ModelAdmin):
    list_display = ('username', 'user', 'success', 'ip', 'created_at')
    list_filter = ('success',)
