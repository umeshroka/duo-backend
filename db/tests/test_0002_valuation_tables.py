import pytest
from psycopg import errors

from test_0001_catalogue_core import add_artist, add_artwork, add_image, must_fail


def add_sale(db, artwork_id, **extra):
    cols = {"artwork_id": artwork_id, "sold": True, "source": "test", **extra}
    names = ", ".join(cols)
    marks = ", ".join(["%s"] * len(cols))
    return db.execute(
        f"INSERT INTO sales ({names}) VALUES ({marks}) RETURNING id",
        list(cols.values()),
    ).fetchone()[0]


def add_appraisal(db, artwork_id, **extra):
    cols = {
        "artwork_id": artwork_id,
        "appraiser_kind": "expert",
        "appraiser": "Test Expert",
        **extra,
    }
    names = ", ".join(cols)
    marks = ", ".join(["%s"] * len(cols))
    return db.execute(
        f"INSERT INTO appraisals ({names}) VALUES ({marks}) RETURNING id",
        list(cols.values()),
    ).fetchone()[0]


def add_embedding(db, image_id, vector="[0.1,0.2,0.3]", model_name="test-model"):
    return db.execute(
        "INSERT INTO embeddings (image_id, model_name, vector) VALUES (%s, %s, %s::vector)"
        " RETURNING id",
        (image_id, model_name, vector),
    ).fetchone()[0]


@pytest.fixture
def work(db):
    return add_artwork(db, add_artist(db))


# --- schema ----------------------------------------------------------------


def test_valuation_tables_and_pgvector_exist(db):
    names = {
        r[0]
        for r in db.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
        )
    }
    assert {"sales", "appraisals", "embeddings"} <= names
    assert db.execute("SELECT 1 FROM pg_extension WHERE extname = 'vector'").fetchone()


def test_no_public_views_for_valuation_tables(db):
    # The exact set of views is asserted in test_0003_marketplace.py; here,
    # no view may read from a valuation table.
    used = {
        r[0]
        for r in db.execute(
            "SELECT table_name FROM information_schema.view_table_usage"
            " WHERE view_schema = 'public'"
        )
    }
    assert used and not used & {"sales", "appraisals", "embeddings"}


# --- sales -------------------------------------------------------------------


def test_sale_full_record(db, work):
    sale_id = add_sale(
        db,
        work,
        venue="Test House",
        city="Hong Kong",
        sale_date="2025-05-01",
        lot_number="101",
        estimate_low=1000,
        estimate_high=2000,
        price=2500,
        currency="HKD",
        premium_included=True,
        source_url="https://example.test/lot/101",
    )
    assert db.execute("SELECT price FROM sales WHERE id = %s", (sale_id,)).fetchone()[0] == 2500


def test_unsold_lot_without_price(db, work):
    add_sale(db, work, sold=False, estimate_low=100, estimate_high=200, currency="SGD")


def test_sale_requires_sold_and_source(db, work):
    must_fail(
        db,
        errors.NotNullViolation,
        "INSERT INTO sales (artwork_id, source) VALUES (%s, 'test')",
        (work,),
    )
    must_fail(
        db,
        errors.NotNullViolation,
        "INSERT INTO sales (artwork_id, sold) VALUES (%s, true)",
        (work,),
    )


def test_sale_amount_needs_currency(db, work):
    with pytest.raises(errors.CheckViolation), db.transaction():
        add_sale(db, work, price=100)


@pytest.mark.parametrize("currency", ["sgd", "SG", "S$D"])
def test_sale_currency_is_iso_code(db, work, currency):
    with pytest.raises(errors.CheckViolation), db.transaction():
        add_sale(db, work, price=100, currency=currency)


def test_sale_estimate_ordered(db, work):
    with pytest.raises(errors.CheckViolation), db.transaction():
        add_sale(db, work, estimate_low=500, estimate_high=100, currency="SGD")


def test_sale_price_not_negative(db, work):
    with pytest.raises(errors.CheckViolation), db.transaction():
        add_sale(db, work, price=-1, currency="SGD")


def test_work_with_sales_cannot_be_deleted(db, work):
    add_sale(db, work)
    must_fail(db, errors.ForeignKeyViolation, "DELETE FROM artworks WHERE id = %s", (work,))


# --- appraisals --------------------------------------------------------------


def test_appraisal_defaults(db, work):
    appraisal_id = add_appraisal(db, work)
    on, conflict, blind = db.execute(
        "SELECT appraised_on, conflict_flag, blind_to_model FROM appraisals WHERE id = %s",
        (appraisal_id,),
    ).fetchone()
    assert on is not None
    assert conflict is False
    assert blind is False


def test_appraisal_full_labelling_guide_row(db, work):
    add_appraisal(
        db,
        work,
        method="comparables",
        attribution="probable",
        value_low=1000,
        value_high=3000,
        currency="SGD",
        confidence="medium",
        purpose="insurance",
        blind_to_model=True,
        notes="test row",
    )


def test_model_appraisal(db, work):
    add_appraisal(db, work, appraiser_kind="model", appraiser="price-model v0")


@pytest.mark.parametrize(
    "column, value",
    [
        ("appraiser_kind", "agent"),
        ("attribution", "genuine"),
        ("confidence", "very high"),
    ],
)
def test_appraisal_rejects_unknown_labels(db, work, column, value):
    with pytest.raises(errors.CheckViolation), db.transaction():
        add_appraisal(db, work, **{column: value})


def test_appraisal_value_ordered_and_has_currency(db, work):
    with pytest.raises(errors.CheckViolation), db.transaction():
        add_appraisal(db, work, value_low=500, value_high=100, currency="SGD")
    with pytest.raises(errors.CheckViolation), db.transaction():
        add_appraisal(db, work, value_low=100, value_high=500)


def test_appraisal_requires_appraiser(db, work):
    must_fail(
        db,
        errors.NotNullViolation,
        "INSERT INTO appraisals (artwork_id, appraiser_kind) VALUES (%s, 'expert')",
        (work,),
    )


# --- embeddings --------------------------------------------------------------


def test_embedding_round_trip_and_distance(db, work):
    image_id = add_image(db, work)
    add_embedding(db, image_id, "[1,0,0]")
    distance = db.execute(
        "SELECT vector <-> '[0,0,0]'::vector FROM embeddings WHERE image_id = %s",
        (image_id,),
    ).fetchone()[0]
    assert distance == pytest.approx(1.0)


def test_one_embedding_per_image_and_model(db, work):
    image_id = add_image(db, work)
    add_embedding(db, image_id, model_name="a")
    add_embedding(db, image_id, "[1,2]", model_name="b")  # other model, other size
    with pytest.raises(errors.UniqueViolation), db.transaction():
        add_embedding(db, image_id, model_name="a")


def test_embeddings_deleted_with_their_image(db, work):
    image_id = add_image(db, work)
    add_embedding(db, image_id)
    db.execute("DELETE FROM artwork_images WHERE id = %s", (image_id,))
    count = db.execute(
        "SELECT count(*) FROM embeddings WHERE image_id = %s", (image_id,)
    ).fetchone()[0]
    assert count == 0
