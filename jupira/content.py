"""Editable page text, the choices that are fixed in code, and starter content.

Text fields support two small marks:
  *word*   -> highlighted in the sand accent colour
  newline  -> line break
"""
from dataclasses import dataclass

from .extensions import db
from .models import Client, ProcessStep, Review, SiteSetting, Work
from .text import slugify


@dataclass(frozen=True)
class Setting:
    key: str
    label: str
    default: str
    kind: str = "text"  # text | textarea | lines | url | email
    section: str = "General"
    help: str = ""
    group: str = "text"
    page: str = "text"  # the admin page it is edited on: text | contact


# The look and set-up of the site. These are not in the admin: change them here. They win over anything
# saved in the database or in an older published version.
FIXED = {
    "theme_mode": "dark",  # dark (the original design) | light | visitor (a sun/moon button in the menu)
    "show_reels_in_menu": "no",  # yes adds a "Reels" link to the menu; /reels works either way
    "placeholder_seconds": "7",  # how long a video without a file "plays"
    "clients_open_slots": "0",  # empty "Your name here" places in the client strip
    "share_image": "",  # picture on share cards, an https:// link; empty = the Jupira logo card
    "search_engines": "yes",  # no hides the site from Google
    "google_code": "",  # Google Search Console ownership code, or its whole HTML tag
    "bing_code": "",  # the same for Bing Webmaster Tools
}

# Homepage sections, top to bottom. The hero is always first and the footer last. Leave one out to hide it.
HOME_SECTIONS = ("work", "about", "process", "clients", "book")

SETTINGS = [
    # Hero
    Setting("hero_eyebrow", "Small line above the headline", "Songs · Micro Dramas · Ads · 3D · AI Films", section="Hero"),
    Setting("hero_line1", "Headline, first line", "If you can dream it,", section="Hero"),
    Setting("hero_line2", "Headline, second line", "we can show it.", section="Hero",
            help="The last two words are shown in the accent colour."),
    Setting("hero_sub", "Line under the headline", "Tell us your story, concept or idea. We'll make it.", section="Hero"),
    Setting("work_hint", "Hint under the video grid", "Drag the videos · Tap a category to watch our work", section="Hero"),
    # About
    Setting("about_eyebrow", "Eyebrow", "About Jupira", section="About"),
    Setting("about_title", "Title", "Named after the\nbiggest planet.", kind="textarea", section="About"),
    Setting("about_text", "Quote", "Jupira comes from *Jupiter*, the biggest planet in the sky. Like it, our ideas have no limits. "
            "Tell us your story, concept or idea. *We'll make it.*", kind="textarea", section="About"),
    Setting("about_pills", "Pills (one per line)", "Any story\nAny concept\nAny idea", kind="lines", section="About"),
    Setting("about_drag_hint", "Hint under Jupiter", "Spin Jupiter ↔ · Move the moon to move the light", section="About"),
    # Process
    Setting("process_eyebrow", "Eyebrow", "How we work", section="Process"),
    Setting("process_title", "Title", "From your idea to\nyour final video.", kind="textarea", section="Process"),
    Setting("process_intro", "Intro", "Five simple steps. Point at any step to see more.", section="Process"),
    # Clients
    Setting("clients_eyebrow", "Eyebrow", "Trusted by creators, studios & founders", section="Clients"),
    Setting("clients_title", "Title", "People we've worked with", section="Clients"),
    # Book
    Setting("book_eyebrow", "Title", "Book your project", section="Book"),
    Setting("book_lead", "Line under the title", "Two taps and your contact. That's all we need to start.", section="Book"),
    Setting("video_lengths", "Length options (one per line)",
            "Up to 30 seconds\n30–60 seconds\n1–3 minutes\n3–10 minutes\nLonger / series", kind="lines", section="Book"),
    Setting("budget_inr", "Budget options in ₹ (one per line)", "₹10k – 25k\n₹25k – 50k\n₹50k – 1L\n₹1L+",
            kind="lines", section="Book"),
    Setting("budget_usd", "Budget options in $ (one per line)", "$150 – 300\n$300 – 600\n$600 – 1,200\n$1,200+",
            kind="lines", section="Book"),
    # Footer
    Setting("footer_title", "Big footer line", "If you can dream it,\n*we can show it.*", kind="textarea", section="Footer"),
    Setting("footer_note", "Footer note", "© 2026 Jupira Studio · From Earth to Jupiter", section="Footer"),
    # Contact details (their own page in the admin)
    Setting("contact_email", "Email", "hello@jupirastudio.com", kind="email", section="On the site", page="contact"),
    Setting("whatsapp_number", "WhatsApp number (with country code)", "", section="On the site", page="contact",
            help="Digits only, e.g. 919876543210. Empty hides the WhatsApp buttons."),
    Setting("youtube_url", "YouTube link", "", kind="url", section="On the site", page="contact"),
    Setting("instagram_url", "Instagram link", "", kind="url", section="On the site", page="contact"),
    Setting("linkedin_url", "LinkedIn link", "", kind="url", section="On the site", page="contact"),
    Setting("alert_emails", "Send new-request emails to", "", kind="lines", section="Booking alerts", page="contact",
            help="One email per line. Only you see this. Empty = the address set on the server (MAIL_ALERT_TO), or the email above."),
    # Other pages
    Setting("reels_title", "Reels page title", "Watch our work", section="Other pages"),
    Setting("work_index_title", "All-work page title", "Selected work", section="Other pages"),
    Setting("case_cta", "Button at the end of a case study", "Start your project →", section="Other pages"),
    Setting("case_link_label", "Link shown while a video plays", "See the full story →", section="Other pages",
            help="Appears under the video grid when the playing work has a case-study page."),
    # Google & sharing
    Setting("page_title", "Browser tab title", "Jupira Studio | AI Films, Ads, 3D & Songs, Bangalore", section="Google & sharing"),
    Setting("meta_description", "Search description",
            "Jupira Studio is a video studio in Bangalore, India, making AI films, ads, 3D, micro dramas and songs "
            "for clients in India and worldwide. Tell us your idea.",
            kind="textarea", section="Google & sharing",
            help="Shown under your name in Google, and on share cards in WhatsApp, Instagram, LinkedIn and X."),
]
SETTINGS_BY_KEY = {s.key: s for s in SETTINGS}


# Search title and description of each category page (/reels/<category>). Without these, Google sees
# six pages with the same words and lists only one of them.
CATEGORY_SEO = {
    "Songs": ("Song & Music Video Production",
              "Songs and music videos made by Jupira Studio in Bangalore, India, for artists and creators worldwide."),
    "Micro Dramas": ("Micro Drama Production",
                     "Short micro dramas by Jupira Studio in Bangalore: story, storyboard and final video, "
                     "for channels and brands in India and worldwide."),
    "Ads": ("Ad Film & Video Ad Production",
            "Video ads by Jupira Studio in Bangalore, for brands and founders in India and worldwide. "
            "Send your idea and budget in ₹ or $."),
    "3D": ("3D Animation & 3D Video",
           "3D videos and animation by Jupira Studio in Bangalore, India, for brands and creators worldwide."),
    "AI Films": ("AI Film & AI Video Production",
                 "AI films and AI videos by Jupira Studio in Bangalore, India, for clients worldwide. "
                 "From your idea to the final video in five steps."),
    "Others": ("Trailers, Intros & More", "Trailers, channel intros and other videos made by Jupira Studio in Bangalore, India."),
}
REELS_SEO = ("Our Work: AI Films, Ads, 3D & Songs",
             "Watch songs, micro dramas, ads, 3D and AI films made by Jupira Studio in Bangalore, India.")

# What a category page says on the page itself: its heading, and the words above its "Book Now" button.
CATEGORY_PAGE = {
    "Songs": ("Songs & music videos",
              "We make songs and music videos for artists and creators. Send us your song, story or idea, "
              "and we plan every scene with you before we make it."),
    "Micro Dramas": ("Micro dramas",
                     "We make short, story-led micro dramas for channels and brands. Send us your story, "
                     "and we turn it into a storyboard, a first draft and a finished video."),
    "Ads": ("Video ads",
            "We make video ads for brands and founders. Tell us what you sell and who it is for, "
            "and pick a budget in rupees or dollars."),
    "3D": ("3D animation",
           "We make 3D videos and animation for brands and creators. Send us your idea with any references, "
           "and we show you a storyboard before the work starts."),
    "AI Films": ("AI films",
                 "We make AI films and AI videos, from a single idea to the final cut. Send us your story or concept, "
                 "and you check the storyboard before we make it."),
    "Others": ("Trailers, intros & more",
               "We also make trailers, channel intros and other videos. Tell us what you need."),
}


def load_settings():
    """All settings as a dict, falling back to defaults for anything not saved."""
    values = {s.key: s.default for s in SETTINGS}
    for row in SiteSetting.query.all():
        if row.key in values:
            values[row.key] = row.value
    return values


def save_setting(key, value):
    spec = SETTINGS_BY_KEY[key]
    row = db.session.get(SiteSetting, key)
    if row is None:
        row = SiteSetting(key=key, setting_group=spec.group)
        db.session.add(row)
    row.value = value


def lines(value):
    return [ln.strip() for ln in (value or "").splitlines() if ln.strip()]


# ---------- starter content (from the original design) ----------

STARTER_WORKS = [
    ("Monsoon Letters", "Micro Dramas", "1:30"), ("Neon Raga", "Songs", "3:12"),
    ("Craving Singularity", "Ads", "0:30"), ("Clay City", "3D", "0:55"),
    ("The Last Orbit", "AI Films", "2:10"), ("Calcutta Nights", "Micro Dramas", "1:45"),
    ("Dusk Anthem", "Songs", "2:48"), ("App Launch", "Ads", "0:45"),
    ("Fuel Stop", "3D", "0:40"), ("Dream Machine", "AI Films", "1:50"),
    ("Channel Intro", "Others", "0:15"), ("Second Chance", "Micro Dramas", "1:20"),
    ("Paper Hearts", "Songs", "3:40"), ("Brand Story", "Ads", "1:00"),
    ("Tiny Worlds", "3D", "0:35"), ("Impossible Dream", "AI Films", "1:05"),
    ("Trailer Cut", "Others", "0:50"), ("Rooftop Promise", "Micro Dramas", "1:35"),
    ("Midnight Drive", "Songs", "2:55"), ("Festival Offer", "Ads", "0:20"),
]

STARTER_CLIENTS = ["Surili Didi", "Star Systems", "Dremkin"]

STARTER_REVIEWS = [
    ("Client review goes here: one or two lines about working with Jupira.", "Client name", "YouTube channel"),
    ("Client review goes here: one or two lines about working with Jupira.", "Client name", "Studio"),
    ("Client review goes here: one or two lines about working with Jupira.", "Client name", "Founder"),
]

STARTER_STEPS = [
    ("idea", "Your idea", "Send us your story, concept or idea with references and budget.",
     "We chat, meet, and share the timeline. Advance is paid after the meeting."),
    ("board", "Storyboard", "We plan every scene as a storyboard for you to check.", "Work starts only after you approve it."),
    ("draft", "First draft", "We make the first version of your video.", "You watch it and tell us what you feel."),
    ("fix", "Corrections", "If you want any changes, send them to us.", "Up to 2 rounds of corrections."),
    ("final", "Final video", "Your finished video is delivered to you.", "Full payment after delivery."),
]


def seed_starter_content():
    """Fill empty tables with the content from the original design. Safe to run twice."""
    added = []
    if not Work.query.first():
        for i, (title, cat, dur) in enumerate(STARTER_WORKS):
            db.session.add(Work(title=title, client_name="Client name", category=cat, duration=dur, sort_order=i,
                                slug=slugify(title)))
        added.append("works")
    if not Client.query.first():
        for i, name in enumerate(STARTER_CLIENTS):
            db.session.add(Client(name=name, sort_order=i))
        added.append("clients")
    if not Review.query.first():
        for i, (quote, author, role) in enumerate(STARTER_REVIEWS):
            db.session.add(Review(quote=quote, author=author, role=role, sort_order=i))
        added.append("reviews")
    if not ProcessStep.query.first():
        for i, (icon, title, body, more) in enumerate(STARTER_STEPS):
            db.session.add(ProcessStep(icon=icon, title=title, body=body, more=more, sort_order=i))
        added.append("process steps")
    db.session.commit()
    return added
