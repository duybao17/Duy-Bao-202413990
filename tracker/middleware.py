from django.contrib.auth import get_user_model, login

LOCAL_USERNAME = 'local'


class LocalUserMiddleware:
    """Single-user mode: no login screen, every visitor is the built-in 'local' user.

    Keeps request.user set so all queries still filter by user. The admin site is
    skipped so a real superuser can still sign in there.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not request.user.is_authenticated and not request.path.startswith('/admin/'):
            User = get_user_model()
            user = User.objects.filter(username=LOCAL_USERNAME).first()
            if user is None:
                user = User.objects.create_user(LOCAL_USERNAME)  # unusable password
            login(request, user, backend='django.contrib.auth.backends.ModelBackend')
        return self.get_response(request)
