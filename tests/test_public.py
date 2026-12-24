from jupira.content import save_setting
from jupira.extensions import db
from jupira.models import BookingRequest


def test_homepage_shows_design_content(client):
    resp = client.get("/")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    for text in ["Monsoon Letters", "Surili Didi", "No idea is", "Earth has one moon", "From your idea to", "Storyboard",
                 "Book your project", "hello@jupirastudio.com", "Micro Dramas"]:
        assert text in html
    assert 'class="accent"' in html  # "show it." highlighted
    assert "Content-Security-Policy" in resp.headers
    assert resp.headers["X-Frame-Options"] == "DENY"


def test_page_text_is_escaped(app, client):
    with app.app_context():
        save_setting("about_text", "Hi <script>alert(1)</script> *bold*")
        db.session.commit()
    html = client.get("/").get_data(as_text=True)
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html
    assert '<em class="hl">bold</em>' in html


def _booking(**over):
    data = {"name": "Rohan Mehta", "email": "rohan@example.com", "whatsapp": "", "contact_via": "Email",
            "video_type": "Ad", "length": "30–60 seconds", "deadline": "2027-01-15", "plan": "An ad",
            "references": ["https://example.com/v", "javascript:alert(1)"], "attachments": ["script.pdf"],
            "currency": "INR", "budget": "₹25k – 50k"}
    data.update(over)
    return data


def test_booking_is_saved(app, client):
    resp = client.post("/book", json=_booking())
    assert resp.status_code == 200 and resp.get_json()["ok"]
    with app.app_context():
        req = BookingRequest.query.one()
        assert req.name == "Rohan Mehta"
        assert req.reference_links == "https://example.com/v"  # non-http links dropped
        assert req.attachment_names == "script.pdf"
        assert req.status == "new"


def test_booking_validation(client):
    resp = client.post("/book", json=_booking(name="", budget="free"))
    assert resp.status_code == 400
    assert "name" in resp.get_json()["error"] and "budget" in resp.get_json()["error"]


def test_booking_with_a_typed_amount_and_no_plan(app, client):
    for sent, currency, saved in [("₹1,50,000", "INR", "₹1,50,000"), ("35000", "INR", "₹35,000"),
                                  ("₹500", "INR", "₹500"), ("₹123456789", "INR", "₹12,34,56,789"),
                                  ("$1,500", "USD", "$1,500")]:
        with app.app_context():
            BookingRequest.query.delete()
            db.session.commit()
        resp = client.post("/book", json=_booking(budget=sent, currency=currency, plan=""))
        assert resp.status_code == 200, resp.get_json()
        with app.app_context():
            assert BookingRequest.query.one().budget == saved


def test_booking_refuses_amounts_that_are_not_numbers(client):
    for bad in ["", "0", "₹0", "₹", "-5", "35k", "₹1,00,00,00,000", "<b>1</b>"]:
        resp = client.post("/book", json=_booking(budget=bad))
        assert resp.status_code == 400 and "budget" in resp.get_json()["error"], bad


def test_booking_honeypot_is_silently_dropped(app, client):
    resp = client.post("/book", json=_booking(company_site="spam.example"))
    assert resp.status_code == 200
    with app.app_context():
        assert BookingRequest.query.count() == 0


def test_phone_menu_and_light_first_load(client, app):
    from jupira.sample import load_samples
    from jupira.site import publish
    with app.app_context():
        load_samples()
        publish("samples")
    html = client.get("/").get_data(as_text=True)
    assert 'id="menuBtn"' in html and 'aria-controls="navMenu"' in html and "js/nav.js" in html
    # grid videos and their pictures are only named here; site.js loads them when they come near the screen
    assert "data-poster=" in html and " poster=" not in html
    reels = client.get("/reels").get_data(as_text=True)
    assert reels.count(" poster=") == 1 and reels.count("data-poster=") > 1
