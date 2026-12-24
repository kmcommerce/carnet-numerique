from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication
from accounts.mfa import required
from accounts.policy import role_enabled

def reserved(user):
    staff = getattr(user, "staff_profile", None)
    return bool(staff and not role_enabled(staff.role))

class StaffJWTAuthentication(JWTAuthentication):
    def get_user(self, validated_token):
        user = super().get_user(validated_token)
        if reserved(user):
            raise AuthenticationFailed("Role unavailable during the pilot.")
        if required(user):
            raise AuthenticationFailed("Administrators must use an MFA-protected browser session.")
        return user
