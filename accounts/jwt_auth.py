from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication
from accounts.mfa import required

class StaffJWTAuthentication(JWTAuthentication):
    def get_user(self, validated_token):
        user = super().get_user(validated_token)
        if required(user):
            raise AuthenticationFailed("Administrators must use an MFA-protected browser session.")
        return user
