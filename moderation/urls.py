from django.urls import path

from moderation import views

urlpatterns = [
    path('moderation/', views.moderation_index, name='moderation_index'),
    path('moderation/contents/', views.content_queue, name='content_queue'),
    path('moderation/contents/<str:kind>/<int:pk>/review/', views.content_review, name='content_review'),

    path('reports/new/', views.report_create, name='report_create'),
    path('reports/<int:pk>/appeal/', views.appeal_create, name='appeal_create'),
    path('moderation/reports/', views.report_list, name='report_list'),
    path('moderation/reports/<int:pk>/', views.report_detail, name='report_detail'),
    path('moderation/reports/<int:pk>/handle/', views.report_handle, name='report_handle'),
    path('moderation/appeals/', views.appeal_list, name='appeal_list'),
    path('moderation/appeals/<int:pk>/review/', views.appeal_review, name='appeal_review'),

    path('moderation/users/', views.user_list, name='user_list'),
    path('moderation/users/<int:pk>/', views.user_detail_admin, name='user_detail_admin'),
    path('moderation/users/<int:pk>/ban/', views.user_ban, name='user_ban'),
    path('moderation/users/<int:pk>/unban/', views.user_unban, name='user_unban'),

    path('moderation/words/', views.word_list, name='word_list'),
    path('moderation/words/<int:pk>/delete/', views.word_delete, name='word_delete'),
    path('moderation/logs/', views.log_list, name='log_list'),
    path('moderation/verifications/', views.verification_list, name='verification_list'),
    path('moderation/verifications/<int:pk>/review/', views.verification_review,
         name='verification_review'),
]
