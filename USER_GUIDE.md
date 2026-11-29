# User Guide — JESUS TOUCH Attendance System

Conference: **Blessed to Be a Blessing**, December 8–9 2026, 8:00–11:00 AM,
Fersal Hotel, Puerto Princesa City.

## 1. Start the app locally

```powershell
python manage.py migrate
python manage.py runserver 127.0.0.1:8000
```

Open: <http://127.0.0.1:8000/>

The app is currently running at that address. Current local state: one staff
account named `admin`, registrations open, attendance disabled until a staff user
enables it in **Day Controls**.

If you forgot the staff password:

```powershell
python manage.py changepassword admin
```

### Mobile use

On phones and tablets, a compact header replaces the desktop navigation. Tap
**Menu** to open links for the current role (attendee or staff). The menu closes
when you choose a link, tap outside it, or press `Esc`. Wide tables scroll
horizontally, and printable badge/voucher sheets keep their print layouts.

## 2. Attendee flow (account already in the uploaded Excel file)

1. Go to <http://127.0.0.1:8000/login/>.
2. Enter your **first name** as the username, for example `juan`.
   - Duplicate first names get `juan2`, `juan3`, etc.
   - If your username was changed by an upload, use the username shown by staff.
3. Password: `YA2026`.
4. You land on **My Dashboard** at `/dashboard/`.
5. If a day is enabled by staff and you have not checked in yet, click:
   - **Click this for Day 1 Attendance**, or
   - **Click this for Day 2 Attendance**.
6. Enter the unique **6-digit voucher code** printed on your slip.
7. Success appears on the dashboard, and the used button changes to:
   **Your attendance for Day X has been recorded.**

Each code works **once**, only for its own day.

## 3. Walk-in / unlisted attendee flow

If your name/account is not in the uploaded Excel list:

1. On the home page, click **Create your account here →**, or open
   <http://127.0.0.1:8000/register/walk-in/>.
2. Enter only:
   - **Name** — your complete name.
   - **Zone / Congregation**.
3. Submit. The app creates your account and redirects to the login page with a
   message showing:
   - your username (first name from your entered name), and
   - the password `YA2026`.
4. Log in and follow the same dashboard + voucher flow above.

Submitting the same name and zone again reuses the existing account instead of
creating a duplicate.

## 4. Staff flow

### Staff login

Open <http://127.0.0.1:8000/staff/login/> and sign in with a staff account
(current local username: `admin`). Non-staff accounts cannot enter.

### Enable attendance

1. Go to **Staff Dashboard** → **Manage Day 1 & Day 2**, or open
   <http://127.0.0.1:8000/staff/days/>.
2. Use the toggle button in the upper right of the Day 1 or Day 2 card to turn
   that day's attendance **On** or **Off**.

The change saves immediately — there is no Save button. Attendees cannot check in
until the relevant day is on.

### Generate and print vouchers

1. In **Day Controls**, click **Manage vouchers** for a day.
2. Click **Generate 100 codes**. Each click adds 100 new unique 6-digit codes;
   existing codes are never deleted.
3. To start over, click **Clear vouchers**. After confirmation, it deletes every
   voucher **and check-in** for that day only. Click **Generate 100 codes** again
   for fresh slips.
4. Click **Printable sheet**.
   - Default: A4.
   - US Letter: add `?paper=letter` to the URL.
5. Print 5 columns × 20 rows per page and distribute one slip per attendee.

### Monitor attendance

Open <http://127.0.0.1:8000/staff/dashboard/>.

The dashboard only shows the **Day 1 Attendees** and **Day 2 Attendees** cards
with each day's live checked-in count. Click either card to open that day's
attendee page.

Each attendee page lists redeemed vouchers only:

- username / first name,
- full name,
- zone / congregation,
- voucher code used,
- timestamp.

The lists update when the page is refreshed.

### Manage accounts

Click **Manage Accounts** on the staff dashboard, or open
<http://127.0.0.1:8000/staff/accounts/>.

- Search by username, first name, full name, zone / congregation, or email.
- Add an account with Username, Full name, Zone / Congregation, and optional Email.
  The password is always `YA2026`.
- **Reset password** sets that account back to `YA2026`.
- **Delete** removes the account. Accounts with attendance or voucher records
  cannot be deleted until those records are removed. Staff accounts are hidden
  and cannot be changed here.

### Spreadsheet / ID badges

Open <http://127.0.0.1:8000/staff/ids/>.

Upload `.xlsx`, `.xlsm`, or `.csv`. Recognized columns include:

- **Full Name** (required)
- **Gmail / Email** (optional but recommended)
- **Zone / Congregation** (optional)

Uploading creates/updates attendee accounts with password `YA2026` and regenerates
badges on the `static/images/id.jpg` template. Only the capitalized first name (`Aa`
format) is printed in the Name placeholder — no full name, badge number, or extra
text. Titles stay with the name, so editing to `Ps. Myrna` prints `Ps. Myrna` and
not just `Ps.`. Existing staff accounts are never modified.

To add one badge without a spreadsheet, open the generated ID preview and click
**+ Add ID**, then type the Name. You can also edit only the name under each
badge on the preview page. All badges use a fixed **140px bold** name font; the
name is top-aligned in the blank Name band.

## 5. Error messages you may see

| Situation | Message |
|---|---|
| Day not enabled by staff | Attendance for Day X is currently closed |
| Invalid day link | Invalid attendance day |
| Code is not 6 digits | Enter a valid 6-digit voucher code |
| Code does not exist | That voucher code was not found |
| Code belongs to another day | This voucher is not valid for the selected day |
| Code already redeemed | This voucher has already been used by another attendee |
| Already checked in that day | Your attendance for Day X has already been recorded |

All failed attempts are shown on the attendee dashboard and do not record attendance.

## 6. Quick verification commands

```powershell
python manage.py test registrations -v 1
python manage.py check
python manage.py makemigrations --check --dry-run
```

Latest result: **48 tests OK**, no system-check issues, no migration changes needed.
