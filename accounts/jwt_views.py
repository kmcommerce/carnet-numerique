from django.contrib.auth import get_user_model
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer, TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from accounts.mfa import required

class StaffTokenSerializer(TokenObtainPairSerializer):
    def validate(self, attrs):
        data = super().validate(attrs)
        if required(self.user):
            raise AuthenticationFailed("Administrators must use an MFA-protected browser session.")
        return data

class StaffRefreshSerializer(TokenRefreshSerializer):
    def validate(self, attrs):
        token = RefreshToken(attrs["refresh"])
        user = get_user_model().objects.filter(pk=token.get("user_id"), is_active=True).first()
        if not user or required(user):
            raise AuthenticationFailed("Account unavailable or MFA browser session required.")
        return super().validate(attrs)

class StaffTokenView(TokenObtainPairView):
    serializer_class = StaffTokenSerializer

class StaffRefreshView(TokenRefreshView):
    serializer_class = StaffRefreshSerializer
