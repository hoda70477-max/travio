import pytest

from apps.accounts.models import Role, User, UserProfile

from .helpers import PASSWORD, bearer, make_user

pytestmark = pytest.mark.django_db

CSRF, REGISTER, LOGIN = "/api/v1/auth/csrf/", "/api/v1/auth/register/", "/api/v1/auth/login/"
REFRESH, LOGOUT, CHANGE_PASSWORD, ME = ("/api/v1/auth/refresh/", "/api/v1/auth/logout/",
                                        "/api/v1/auth/password/change/", "/api/v1/users/me/")
COOKIE = "travio_refresh"


def csrf_login(client, email, password=PASSWORD):
    client.get(CSRF)
    token = client.cookies["csrftoken"].value
    response = client.post(LOGIN, {"email": email, "password": password}, format="json")
    assert response.status_code == 200, response.content
    return token, response


# ---------------------------------------------------------------- registration
def test_register_creates_a_passenger_with_profile_and_refresh_cookie(api):
    response = api.post(REGISTER, {"email": "New.User@Example.com", "password": PASSWORD,
                                   "first_name": "New", "last_name": "User"}, format="json")
    assert response.status_code == 201, response.content
    body = response.json()
    assert body["user"]["email"] == "new.user@example.com"
    assert body["user"]["role"] == "PASSENGER"
    assert body["access"] and body["expires_in"] > 0
    assert "refresh" not in body                       # the refresh token is only ever in the cookie
    cookie = response.cookies[COOKIE]
    assert cookie["httponly"]
    assert cookie["path"] == "/api/v1/auth/"
    assert cookie["samesite"] == "Lax"
    user = User.objects.get(email="new.user@example.com")
    assert UserProfile.objects.filter(user=user).exists()
    assert user.password != PASSWORD and user.check_password(PASSWORD)


def test_register_cannot_choose_a_role(api):
    response = api.post(REGISTER, {"email": "sneaky@example.com", "password": PASSWORD, "first_name": "S",
                                   "last_name": "N", "role": "ADMIN", "is_staff": True}, format="json")
    assert response.status_code == 201
    user = User.objects.get(email="sneaky@example.com")
    assert user.role == Role.PASSENGER and not user.is_staff and not user.is_superuser


def test_register_rejects_weak_password_with_problem_json(api):
    response = api.post(REGISTER, {"email": "weak@example.com", "password": "12345678",
                                   "first_name": "W", "last_name": "P"}, format="json")
    assert response.status_code == 400
    assert response["Content-Type"].startswith("application/problem+json")
    body = response.json()
    assert body["status"] == 400 and "password" in body["errors"]
    assert not User.objects.filter(email="weak@example.com").exists()


def test_register_rejects_duplicate_email_case_insensitively(api, passenger):
    response = api.post(REGISTER, {"email": "PAT@example.com", "password": PASSWORD,
                                   "first_name": "P", "last_name": "L"}, format="json")
    assert response.status_code == 400
    assert "email" in response.json()["errors"]


def test_register_requires_all_fields(api):
    response = api.post(REGISTER, {"email": "a@example.com"}, format="json")
    assert response.status_code == 400
    assert {"password", "first_name", "last_name"} <= set(response.json()["errors"])


# ---------------------------------------------------------------- login
def test_login_success(api, passenger):
    response = api.post(LOGIN, {"email": "PAT@example.com", "password": PASSWORD}, format="json")
    assert response.status_code == 200
    assert response.json()["user"]["email"] == "pat@example.com"
    assert response.cookies[COOKIE]["httponly"]
    passenger.refresh_from_db()
    assert passenger.last_login is not None


def test_login_failures_are_indistinguishable_and_set_no_cookie(api, passenger):
    wrong_password = api.post(LOGIN, {"email": "pat@example.com", "password": "nope"}, format="json")
    unknown_email = api.post(LOGIN, {"email": "ghost@example.com", "password": PASSWORD}, format="json")
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json()["detail"] == unknown_email.json()["detail"]
    assert COOKIE not in wrong_password.cookies and COOKIE not in unknown_email.cookies


def test_inactive_user_cannot_log_in(api, passenger):
    passenger.is_active = False
    passenger.save()
    assert api.post(LOGIN, {"email": passenger.email, "password": PASSWORD}, format="json").status_code == 401


# ---------------------------------------------------------------- current user
def test_me_requires_authentication(api):
    assert api.get(ME).status_code == 401


def test_me_returns_account_and_profile(api, passenger):
    response = bearer(api, passenger).get(ME)
    assert response.status_code == 200
    assert response.json()["email"] == "pat@example.com"
    assert response.json()["profile"]["preferred_currency"] == "USD"


def test_me_patch_updates_names_and_profile_but_never_role_or_email(api, passenger):
    response = bearer(api, passenger).patch(ME, {
        "first_name": "Patricia", "role": "ADMIN", "email": "other@example.com",
        "profile": {"nationality": "EG", "phone": "+201000000000"}}, format="json")
    assert response.status_code == 200, response.content
    passenger.refresh_from_db()
    assert passenger.first_name == "Patricia"
    assert passenger.role == Role.PASSENGER and passenger.email == "pat@example.com"
    assert passenger.profile.nationality == "EG"


def test_me_patch_validates_nationality(api, passenger):
    response = bearer(api, passenger).patch(ME, {"profile": {"nationality": "egypt"}}, format="json")
    assert response.status_code == 400


# ---------------------------------------------------------------- refresh / CSRF / rotation
def test_refresh_requires_csrf_token(csrf_api, passenger):
    csrf_login(csrf_api, passenger.email)
    response = csrf_api.post(REFRESH)                       # cookie present, but no X-CSRFToken header
    assert response.status_code == 403
    assert response["Content-Type"].startswith("application/problem+json")


def test_refresh_rotates_the_cookie_and_returns_a_working_access_token(csrf_api, passenger):
    token, _ = csrf_login(csrf_api, passenger.email)
    old_cookie = csrf_api.cookies[COOKIE].value
    response = csrf_api.post(REFRESH, HTTP_X_CSRFTOKEN=token)
    assert response.status_code == 200, response.content
    assert csrf_api.cookies[COOKIE].value != old_cookie
    csrf_api.credentials(HTTP_AUTHORIZATION=f"Bearer {response.json()['access']}")
    assert csrf_api.get(ME).status_code == 200


def test_a_used_refresh_token_cannot_be_replayed(csrf_api, passenger):
    token, _ = csrf_login(csrf_api, passenger.email)
    old_cookie = csrf_api.cookies[COOKIE].value
    assert csrf_api.post(REFRESH, HTTP_X_CSRFTOKEN=token).status_code == 200
    csrf_api.cookies[COOKIE] = old_cookie                    # attacker replays the previous token
    response = csrf_api.post(REFRESH, HTTP_X_CSRFTOKEN=token)
    assert response.status_code == 401
    assert response.cookies[COOKIE].value == ""              # and the cookie is cleared


def test_refresh_without_a_cookie_is_unauthorized(csrf_api):
    csrf_api.get(CSRF)
    token = csrf_api.cookies["csrftoken"].value
    assert csrf_api.post(REFRESH, HTTP_X_CSRFTOKEN=token).status_code == 401


def test_refresh_fails_for_a_deactivated_user(csrf_api, passenger):
    token, _ = csrf_login(csrf_api, passenger.email)
    passenger.is_active = False
    passenger.save()
    assert csrf_api.post(REFRESH, HTTP_X_CSRFTOKEN=token).status_code == 401


# ---------------------------------------------------------------- logout
def test_logout_requires_csrf(csrf_api, passenger):
    csrf_login(csrf_api, passenger.email)
    assert csrf_api.post(LOGOUT).status_code == 403


def test_logout_revokes_the_refresh_token_and_clears_the_cookie(csrf_api, passenger):
    token, _ = csrf_login(csrf_api, passenger.email)
    old_cookie = csrf_api.cookies[COOKIE].value
    response = csrf_api.post(LOGOUT, HTTP_X_CSRFTOKEN=token)
    assert response.status_code == 204
    assert response.cookies[COOKIE].value == ""
    csrf_api.cookies[COOKIE] = old_cookie
    assert csrf_api.post(REFRESH, HTTP_X_CSRFTOKEN=token).status_code == 401


def test_logout_without_a_session_is_still_204(csrf_api):
    csrf_api.get(CSRF)
    token = csrf_api.cookies["csrftoken"].value
    assert csrf_api.post(LOGOUT, HTTP_X_CSRFTOKEN=token).status_code == 204


# ---------------------------------------------------------------- password change
def test_password_change_requires_the_old_password(api, passenger):
    response = bearer(api, passenger).post(CHANGE_PASSWORD, {"old_password": "wrong", "new_password": "An0ther-Str0ng-One!"},
                                           format="json")
    assert response.status_code == 400 and "old_password" in response.json()["errors"]


def test_password_change_rejects_weak_new_password(api, passenger):
    response = bearer(api, passenger).post(CHANGE_PASSWORD, {"old_password": PASSWORD, "new_password": "password"},
                                           format="json")
    assert response.status_code == 400 and "new_password" in response.json()["errors"]


def test_password_change_signs_out_every_session(csrf_api, api, passenger):
    token, login = csrf_login(csrf_api, passenger.email)
    old_cookie = csrf_api.cookies[COOKIE].value
    csrf_api.credentials(HTTP_AUTHORIZATION=f"Bearer {login.json()['access']}")
    response = csrf_api.post(CHANGE_PASSWORD, {"old_password": PASSWORD, "new_password": "An0ther-Str0ng-One!"},
                             format="json")
    assert response.status_code == 204
    csrf_api.credentials()
    csrf_api.cookies[COOKIE] = old_cookie
    assert csrf_api.post(REFRESH, HTTP_X_CSRFTOKEN=token).status_code == 401
    assert api.post(LOGIN, {"email": passenger.email, "password": PASSWORD}, format="json").status_code == 401
    assert api.post(LOGIN, {"email": passenger.email, "password": "An0ther-Str0ng-One!"}, format="json").status_code == 200
