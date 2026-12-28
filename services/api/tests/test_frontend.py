"""The current website (duo-frontend, the React app in src/) works on this API unchanged.

Two things are checked: a browser lets the website's pages call the API from
another address (CORS), and every field those pages read is in the answers.
The field lists were copied by hand from duo-frontend's src/ on 28 Dec 2026;
if a page starts reading a new field, add it here. All data is made up.
"""

import base64
import json

import pytest
from fastapi.testclient import TestClient

from app.main import app
from test_security import TEST_SECRET

WEBSITE = "http://localhost:5173"  # where the website runs on Umesh's computer
SIGN_UP = {
    "email": "visitor@example.com", "password": "a made-up password",
    "firstName": "Vi", "lastName": "Sitor", "phoneNumber": "+65 1111 1111",
}
ENQUIRY = {"subject": "A question", "message": "Is this available?"}


# --- CORS: may a page at another address call the API? ---------------------------


@pytest.mark.parametrize("address, status", [("/", 200), ("/no-such-page", 404), ("/users/profile", 401)])
def test_any_website_may_read_answers_and_errors(client, address, status):
    response = client.get(address, headers={"Origin": WEBSITE})
    assert response.status_code == status
    assert response.headers["access-control-allow-origin"] == "*"
    # Without this header browsers send no cookies along, the same as Express.
    assert "access-control-allow-credentials" not in response.headers


@pytest.mark.parametrize(
    "method, address",
    [
        ("POST", "/auth/sign-in"),
        ("POST", "/artwork-enquiries"),
        ("PUT", "/users/profile"),
        ("DELETE", "/users/profile"),
    ],
)
def test_browser_permission_check_passes(client, method, address):
    # Before a request with JSON or a login token, the browser first asks
    # "may I?" with an OPTIONS request (a "preflight"). It must get a yes.
    response = client.options(
        address,
        headers={
            "Origin": WEBSITE,
            "Access-Control-Request-Method": method,
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "*"
    assert method in response.headers["access-control-allow-methods"]
    allowed = response.headers["access-control-allow-headers"].lower()
    assert "authorization" in allowed and "content-type" in allowed


# --- Every field the pages read ---------------------------------------------------


@pytest.fixture
def api(database, db, monkeypatch):
    """The app on one of everything, with every field the pages read filled in."""
    monkeypatch.setenv("JWT_SECRET", TEST_SECRET)
    db.execute(
        "INSERT INTO artists (id, name_en, bio, about, nationality, birth_year, death_year,"
        " is_featured) VALUES ('1', 'Artist One', 'Bio', 'About', 'Singaporean', 1950, 2020, true)"
    )
    db.execute(
        "INSERT INTO artworks (id, artist_id, title_en, description, long_description, medium,"
        " category, mounting, height_cm, width_cm, year, tags, is_featured, source, usage_rights)"
        " VALUES ('CC09', '1', 'Work Nine', 'Short', 'Long', 'Paper', 'Calligraphy', 'Scroll',"
        " 136, 34, 1999, '{poem}', true, 'marketplace', 'display')"
    )
    db.execute(
        "INSERT INTO artwork_images (artwork_id, kind, storage_path, store, is_primary, source,"
        " usage_rights) VALUES ('CC09', 'full', 'https://img.example/w.jpg', 'cloudinary', true,"
        " 'marketplace', 'display')"
    )
    db.execute(
        "INSERT INTO media_articles (id, artist_id, title, source, url, image_url, content, date)"
        " VALUES ('a1', '1', 'Press', 'A paper', 'https://news.example/1',"
        " 'https://img.example/a.jpg', 'Text', '2025-01-01')"
    )
    db.execute(
        "INSERT INTO editorials (id, title, content, image_url, author, tags, published_at)"
        " VALUES ('e1', 'Essay', 'Text', 'https://img.example/e.jpg', 'A Writer', '{ink}',"
        " '2025-01-01')"
    )
    db.execute(
        "INSERT INTO masterclasses (id, title, description, image_url)"
        " VALUES ('m1', 'Seals', 'Carve one', 'https://img.example/m.jpg')"
    )
    db.execute(
        "INSERT INTO services (id, title, description, image_url, type)"
        " VALUES ('s1', 'Repair', 'Mend a scroll', 'https://img.example/s.jpg', 'Restoration')"
    )
    db.commit()
    with TestClient(app) as test_client:
        yield test_client
    db.rollback()
    db.execute("TRUNCATE users, artists, artworks, editorials, masterclasses, services CASCADE")
    db.commit()


# (address, where in the answer, fields read there, by which files in src/components)
PAGE_READS = [
    ("/artists", [0], "id name nationality birthYear deathYear bio artworks", "ArtistList"),
    ("/artists", [0, "artworks", 0], "imageUrl", "ArtistList"),
    ("/artists/featured", [], "id name artworks", "Landing"),
    ("/artists/featured", ["artworks", 0], "imageUrl", "Landing"),
    (
        "/artists/1", [],
        "name nationality birthYear deathYear bio about artworks mediaArticles", "ArtistDetail",
    ),
    ("/artists/1", ["artworks", 0], "id title imageUrl year medium isFeatured", "ArtistDetail"),
    ("/artists/1", ["mediaArticles", 0], "id title imageUrl url date content", "ArtistDetail"),
    ("/artworks", [0], "id title imageUrl year isFeatured artist", "ArtworkList, Landing"),
    ("/artworks", [0, "artist"], "name", "ArtworkList, Landing"),
    (
        "/artworks/CC09", [],
        "title imageUrl year medium category mounting heightCm widthCm description"
        " longDescription additionalTags artist", "ArtworkDetail, ArtworkEnquiry",
    ),
    ("/artworks/CC09", ["artist"], "id name", "ArtworkDetail, ArtworkEnquiry"),
    ("/editorials", [0], "id title imageUrl author publishedAt tags", "EditorialList, Landing"),
    ("/editorials/e1", [], "title content imageUrl author publishedAt tags", "EditorialDetail"),
    ("/masterclasses", [0], "id title description imageUrl", "MasterclassList, MasterclassEnquiry"),
    ("/services", [0], "id title description imageUrl type", "ServiceList, ServiceEnquiry"),
]


@pytest.mark.parametrize(
    "address, path, fields, read_by",
    PAGE_READS,
    ids=[f"{address} {path} {read_by}" for address, path, _, read_by in PAGE_READS],
)
def test_every_field_a_page_reads_is_sent(api, address, path, fields, read_by):
    response = api.get(address, headers={"Origin": WEBSITE})
    assert response.status_code == 200
    part = response.json()
    for step in path:  # walk in, e.g. [0, "artworks", 0] is answer[0].artworks[0]
        part = part[step]
    # The database has a value for every one of these, so none may be missing or empty.
    missing = [field for field in fields.split() if part.get(field) in (None, "", [])]
    assert missing == [], f"{read_by} reads these from {address}, but they are missing"


def read_token_like_the_website(token):
    """UserContext.jsx: JSON.parse(atob(token.split('.')[1])).payload"""
    middle = token.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(middle + "=" * (-len(middle) % 4)))["payload"]


def test_a_visitors_whole_visit(api):
    """Sign up, sign in, edit the profile, send all three enquiries, delete the account."""
    answer = api.post("/auth/sign-up", json=SIGN_UP).json()
    assert answer["user"]["firstName"] == "Vi"  # the menu bar shows it
    answer = api.post(
        "/auth/sign-in", json={"email": SIGN_UP["email"], "password": SIGN_UP["password"]}
    ).json()
    assert {"firstName", "lastName", "email"} <= set(answer["user"])

    # After a page reload the website takes the user from the token instead.
    from_token = read_token_like_the_website(answer["token"])
    profile = {key: value for key, value in SIGN_UP.items() if key != "password"}
    assert {key: from_token[key] for key in profile} == profile

    login = {"Authorization": f"Bearer {answer['token']}"}
    # The profile form sends all four fields and then shows what comes back.
    changed = {**profile, "firstName": "Viv"}
    updated = api.put("/users/profile", json=changed, headers=login).json()
    assert {key: updated[key] for key in changed} == changed

    for address, extra in [
        ("/artwork-enquiries", {"artworkId": "CC09"}),
        ("/service-enquiries", {"serviceId": "s1"}),
        ("/masterclass-enquiries", {"masterclassId": "m1", "selectedType": "Individual"}),
    ]:
        response = api.post(address, json={**ENQUIRY, **extra}, headers=login)
        assert response.status_code == 201
        assert "error" not in response.json()

    assert api.delete("/users/profile", headers=login).status_code == 200
