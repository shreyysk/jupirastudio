# How jupirastudio.in runs

The site is live. This page says where each part lives, how changes get there, and how to set it up again if you ever have to. Everything runs on free plans.

```
Visitors ──> Cloudflare Pages: jupirastudio.in (plain files from site/ on GitHub)
                │ booking form, stats
                ▼
           Render: api.jupirastudio.in (Flask: admin and bookings) ──> Neon (Postgres database)
                │                                                  └─> Cloudflare R2 (videos, images, files)
                └─> Resend (alerts and password-reset codes)
```

## Changing the site

1. Sign in to the admin, edit, then press **Publish**.
2. Publish starts the "Publish site" workflow on GitHub. It copies the published pages to `site/`, and Cloudflare Pages puts them online, usually within a few minutes. This needs [the GitHub key](#the-github-key).
3. If the admin says the site was not told to update: GitHub › **Actions** › **Publish site** › **Run workflow**. A schedule also runs it as a backup, but GitHub can start that hours late.

Don't export or edit `site/` by hand; the next publish would overwrite it. For video formats and sizes, open **Work** › **How to prepare videos and photos** in the admin.

## The GitHub key

Publish and the light versions of uploaded films both use this key. When it expires, both stop until there is a new one.

It lets the Publish button start the workflow. It is free and can only control Actions in this one repository; it can't change code.

1. Signed in to GitHub as `shreyysk`, open [this filled-in form](https://github.com/settings/personal-access-tokens/new?name=Jupira+publish+button&description=Lets+the+admin+start+the+site+update&target_name=shreyysk&expires_in=366&actions=write).
2. Under **Repository access**, choose **Only select repositories** and pick `jupirastudio`.
3. Under **Permissions**, check that **Actions** says **Read and write**. Leave everything else as it is.
4. Press **Generate token** and copy the key (it starts with `github_pat_`). GitHub shows it only once.
5. Render › `jupira-api` › **Environment** › add a variable: name `GITHUB_PUBLISH_KEY`, value the key. Save and let it deploy.
6. In the admin, press **Publish**. The message should say the public site is updating.

Never put the key in a file, a chat or this repository. It lasts a year; when it expires, the admin says so after you publish. Then make a new one and replace the value in Render.

## Updating the code

Merging to `main` updates the server by itself: Render's Auto-Deploy is on, through its GitHub app. Changes to only `site/`, `docs/` or `tests/` don't restart it. If a deploy didn't start: Render › `jupira-api` › **Manual Deploy** › **Deploy latest commit**. The public pages then follow by themselves, usually within about 10 minutes; unpublished drafts stay private. If that fails, GitHub › **Actions** › **Publish site** shows why, and **Update public site** in the admin (your account › **History**) starts it again. Database updates run by themselves when it starts. Don't merge or deploy during a video upload, because the restart cuts it off.

## Email

- **Receiving:** Cloudflare Email Routing forwards the addresses at jupirastudio.in to the studio's Gmail, where filters label them.
- **Sending:** Gmail › **Settings** › **Accounts and Import** › **Send mail as**, through `smtp.resend.com`, port `587`, TLS, username `resend`. The password is a Resend API key.
- Resend's free plan sends 100 emails a day. Keep its "receiving" option off, or it competes with Cloudflare for incoming mail.
- The domain rejects mail that isn't signed for it, so don't send as jupirastudio.in through Gmail's own server.

## Google and Bing

1. [Google Search Console](https://search.google.com/search-console): add `https://jupirastudio.in` as a **URL prefix**, open **HTML tag** and copy the tag.
2. Put the tag in `google_code` under `FIXED` in `jupira/content.py` and merge it (or ask Claude to). Once the public site has updated, press **Verify** in Search Console. Leave the code there, or Google drops the ownership.
3. In Search Console, open **Sitemaps** and submit `sitemap.xml`. For a new page, paste its address into the search bar at the top and press **Request indexing**.
4. [Bing Webmaster Tools](https://www.bing.com/webmasters): sign in and choose **Import from Google Search Console**. `bing_code`, next to `google_code`, is only for adding the site by hand.

After every publish, the "Publish site" workflow also tells Bing which pages changed (IndexNow). Google doesn't take part in that; it reads the sitemap. Being listed can still take days or weeks, and neither promises it.

## Free limits to know

| Part | Limit |
|---|---|
| Render | Sleeps after 15 quiet minutes, then takes about a minute to wake. 5 GB outgoing traffic a month; videos don't count, because they go straight to and from R2. |
| Cloudflare R2 | 10 GB free, then it charges. The admin stops uploads at 9.5 GB. |
| Resend | 100 emails a day. |
| GitHub | Pauses the workflow's schedule after 60 days without a commit. The Actions page shows a button to turn it on again. |

## Setting it up again

1. **Neon:** new project, region Singapore. Copy the connection string.
2. **Cloudflare R2:** create `jupira-media` (public, custom domain `media.jupirastudio.in`) and `jupira-private` (leave private). Create an API token with **Object Read & Write** for those two buckets.
3. **Resend:** add the domain, add the DNS records it shows, and create an API key with sending access.
4. **Render:** **New** › **Blueprint** › this repository. `render.yaml` holds the fixed settings and Render asks for the rest:

   | Setting | Value |
   |---|---|
   | `ADMIN_URL_PREFIX` | your admin path. Keep it out of this public repository. |
   | `ADMIN_EMAIL` | where password-reset codes go |
   | `DATABASE_URL` | the Neon connection string. If it is empty, the server uses a temporary database that is lost on restart. |
   | `S3_ENDPOINT_URL` | `https://<Cloudflare Account ID>.r2.cloudflarestorage.com` |
   | `S3_PUBLIC_URL` | `https://media.jupirastudio.in` |
   | `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY` | from the R2 token |
   | `RESEND_API_KEY` | from Resend |
   | `MAIL_FROM` | the address alerts and reset codes come from, on the domain added in Resend |
   | `MAIL_ALERT_TO` | who gets booking alerts |
   | `ADMIN_SETUP` | `on` for now; step 5 turns it off |
   | `GITHUB_PUBLISH_KEY` | see [The GitHub key](#the-github-key) |

   Then add the custom domain `api.jupirastudio.in`.
5. Open `https://api.jupirastudio.in<your admin path>/setup` to make the first admin, then set `ADMIN_SETUP` to `off`.
6. In the admin's upload guide, copy the CORS policy into `jupira-media` › **Settings** › **CORS Policy**, so uploads skip Render.
7. **Cloudflare Pages:** connect this repository, no build command, output folder `site`. Add the domain `jupirastudio.in`.
8. **Google Search Console:** see [Google and Bing](#google-and-bing).

## If something goes wrong

- **The admin takes a minute to open:** the free server was asleep. It is quick after that.
- **A change isn't on the site:** check that you pressed **Publish** and read the message it showed, then look at GitHub › **Actions** › **Publish site**.
- **The booking form says "Could not send":** open `https://api.jupirastudio.in/healthz`. If it doesn't answer, look at the logs in Render.
- **No emails:** use **Send a test email** on the admin's account page.
- **Forgot your password:** use **Forgot password?** on the sign-in page.
