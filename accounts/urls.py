from django.urls import path, include
from dj_rest_auth.registration.views import RegisterView
from dj_rest_auth.views import LoginView, PasswordResetView, PasswordResetConfirmView
from .views import ProfileDetailUpdateView

urlpatterns = [
    # Explicitly clear authentication_classes for public auth endpoints so expired headers do not block them
    path("auth/registration/", RegisterView.as_view(authentication_classes=[]), name="rest_register"),
    path("auth/login/", LoginView.as_view(authentication_classes=[]), name="rest_login"),
    path("auth/password/reset/", PasswordResetView.as_view(authentication_classes=[]), name="rest_password_reset"),
    path("auth/password/reset/confirm/", PasswordResetConfirmView.as_view(authentication_classes=[]), name="rest_password_reset_confirm"),
    path("auth/", include("dj_rest_auth.urls")),
    path("auth/registration/", include("dj_rest_auth.registration.urls")),
    path("me/", ProfileDetailUpdateView.as_view(), name="account-profile"),
]
