# Start here

This is a beginner's guide. You don't need to know any code.

## What you have

- **Your website**: the Jupira Studio portfolio, with the same design, text and animations as the file you gave. Visitors can watch your work and send a booking request, and they never need to log in.
- **A private admin panel**: a secret web address, opened with a password and a 6-digit code from your phone. From there you can:
  - add, change, reorder or hide videos, clients, reviews and process steps
  - upload files
  - edit any text on the site
  - read booking requests and see visitor numbers
  - **Publish** your changes when they're ready

You can run all of this on your own computer first. It needs **no accounts and no internet services**: it uses a file on your computer as its database and a folder for uploads.

---

## Part 1: See it on your own Windows computer (about 15 minutes)

### Step 1. Install Python (one time)
1. Go to **https://www.python.org/downloads/** and click the big yellow **Download Python** button.
2. Open the file you downloaded.
3. **Important:** on the first screen, tick **"Add python.exe to PATH"**, then click **Install Now**.
4. When it finishes, click **Close**.

### Step 2. Get an authenticator app on your phone (one time)
Install **Google Authenticator**, or **Microsoft Authenticator**, from your phone's app store. It gives you the 6-digit code for signing in to your admin.

### Step 3. Download the project
1. Go to **https://github.com/shreyysk/jupirastudio** and sign in.
2. If the pull request isn't merged yet, open **Pull requests**, click the open one, then **Merge pull request** › **Confirm merge**.
3. Back on the main page, click the green **Code** button › **Download ZIP**.
4. Find the ZIP in your Downloads folder. Right-click it › **Extract All…** › **Extract**.

### Step 4. Double-click `start.bat`
1. Open the extracted folder (`jupirastudio-main`) and double-click **start.bat**.
   - If Windows shows "Windows protected your PC", click **More info** › **Run anyway**. It's your own file.
2. The first time, it sets everything up. This takes 1–3 minutes. Then it asks you to:
   - type an **admin name**, e.g. `shreyas`, and press Enter
   - type a **password** twice. It must be at least 12 characters. Nothing appears on screen while you type; that's normal.
   - **scan the QR code** with your authenticator app: tap **+** › **Scan a QR code**. If the QR code looks broken, choose **Enter a setup key** and type in the key shown under it.
3. Your browser opens your website at `http://127.0.0.1:5000/`.
4. The black window shows **"Your admin: http://127.0.0.1:5000/studio-…/login"**. Write that address down. It is your secret admin door.

### Step 5. Try the admin
1. Open your admin address, then type your name, your password and the 6-digit code from your phone.
2. Try changing something, for example **Page text** › change a heading › **Save**.
3. Click **Preview** at the top to see it, then **Publish** to make it live.
4. To stop the site, close the black window. To start it again later, double-click `start.bat`. It skips the setup from then on.

> Everything in Part 1 stays on your computer. Nobody else can see it.

---

## Part 2: Put it on the internet (later, when you're ready)

Do this only when you're happy with the site on your computer. You'll make a few free accounts (a database, file storage, the admin server and Netlify). A helper script asks for each value one at a time and tells you where to click to find it.

Follow **[GO-LIVE.md](GO-LIVE.md)**. In short:

1. Install **Git** from **https://git-scm.com/download/win**. Click Next on every screen.
2. Open the project folder, right-click an empty space › **Open in Terminal**, and type `py scripts\golive.py`.
3. Answer its questions, with GO-LIVE.md open beside it.

---

## If something goes wrong

| What you see | What to do |
|---|---|
| "Python is not installed yet" | Do Step 1 again, and make sure you tick **Add python.exe to PATH**. |
| The window closes straight away | Right-click inside the folder › **Open in Terminal**, type `py scripts\start.py`, and read the message. |
| "Address already in use" | The site is already running in another window. Use that one, or close it first. |
| The 6-digit code is refused | Check that your phone's time is set automatically, then wait for a fresh code. |
| You forgot the admin address | In the project folder, open the `.env` file with Notepad. It's the `ADMIN_URL_PREFIX=` line. |
| You lost your phone | In a terminal in the project folder: `.venv\Scripts\flask reset-2fa shreyas`, then scan the new QR code. |
