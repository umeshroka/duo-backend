"""Checks for the API starter: the health address and the basics around it."""


def test_health_says_ok(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_root_shows_the_express_text(client):
    response = client.get("/")
    assert (response.status_code, response.text) == (200, "Duo API is running!")
    assert response.headers["content-type"] == "text/html; charset=utf-8"


def test_health_is_json(client):
    response = client.get("/health")
    assert response.headers["content-type"] == "application/json"


def test_health_only_answers_get(client):
    response = client.post("/health")
    assert response.status_code == 405


def test_unknown_address_is_404(client):
    response = client.get("/no-such-page")
    assert response.status_code == 404


def test_api_description_lists_every_address(client):
    # FastAPI publishes a machine-readable list of every address at /openapi.json.
    response = client.get("/openapi.json")
    assert response.status_code == 200
    spec = response.json()
    assert spec["info"]["title"] == "Duo API"
    assert set(spec["paths"]) == {
        "/", "/health", "/auth/sign-up", "/auth/sign-in", "/users/profile",
        "/artists", "/artists/featured", "/artists/{artist_id}",
        "/artworks", "/artworks/{artwork_id}",
        "/editorials", "/editorials/{editorial_id}", "/masterclasses", "/services",
        "/artwork-enquiries", "/service-enquiries", "/masterclass-enquiries",
    }


def test_errors_use_the_express_shape(client):
    # The website reads data.error, so errors must not come back as {"detail": ...}.
    assert client.get("/no-such-page").json() == {"error": "Not Found"}
    assert client.post("/health").json() == {"error": "Method Not Allowed"}
