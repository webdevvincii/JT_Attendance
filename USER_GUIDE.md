# JesusTouch_YA_2026 User Guide

Live website: <https://jesustouch-ya2026.vercel.app>

Event details:

- Day 1: December 8, 2026, 8:00–11:00 AM
- Day 2: December 9, 2026, 8:00–11:00 AM
- Venue: Fersal Hotel, Puerto Princesa City

There are three practical roles: **Staff/Admin**, **Attendee**, and **Walk-in registration**.

---

## 1. Staff / Admin

Use this role to manage accounts, open/close attendance, generate vouchers, print IDs, and export attendee lists.

### Login

<https://jesustouch-ya2026.vercel.app/staff/login/>

```text
Username: admin
Password: the STAFF_PASSWORD configured in Vercel
```

Non-staff accounts are rejected on this login page.

### Main links

| Purpose | Link |
| --- | --- |
| Staff login | <https://jesustouch-ya2026.vercel.app/staff/login/> |
| Dashboard | <https://jesustouch-ya2026.vercel.app/staff/dashboard/> |
| Account Management | <https://jesustouch-ya2026.vercel.app/staff/accounts/> |
| Day 1 attendees | <https://jesustouch-ya2026.vercel.app/staff/attendees/1/> |
| Day 2 attendees | <https://jesustouch-ya2026.vercel.app/staff/attendees/2/> |
| Export Day 1 CSV | <https://jesustouch-ya2026.vercel.app/staff/export/1/> |
| Export Day 2 CSV | <https://jesustouch-ya2026.vercel.app/staff/export/2/> |
| Day controls / toggles | <https://jesustouch-ya2026.vercel.app/staff/days/> |
| Day 1 vouchers | <https://jesustouch-ya2026.vercel.app/staff/days/1/vouchers/> |
| Day 2 vouchers | <https://jesustouch-ya2026.vercel.app/staff/days/2/vouchers/> |
| Day 1 voucher sheet | <https://jesustouch-ya2026.vercel.app/staff/days/1/vouchers/print/> |
| Day 2 voucher sheet | <https://jesustouch-ya2026.vercel.app/staff/days/2/vouchers/print/> |
| ID badge generator | <https://jesustouch-ya2026.vercel.app/staff/ids/> |
| Add badge name | <https://jesustouch-ya2026.vercel.app/staff/ids/add/> |
| Preview badges | <https://jesustouch-ya2026.vercel.app/staff/ids/preview/> |
| Print badges | <https://jesustouch-ya2026.vercel.app/staff/ids/print/> |
| Download badge ZIP | <https://jesustouch-ya2026.vercel.app/staff/ids/download/> |
| Clear badges | <https://jesustouch-ya2026.vercel.app/staff/ids/clear/> |
| Completion certificates | <https://jesustouch-ya2026.vercel.app/staff/certificates/> |
| Print completion certificates | <https://jesustouch-ya2026.vercel.app/staff/certificates/print/> |
| Staff logout | <https://jesustouch-ya2026.vercel.app/staff/logout/> |

### Staff workflow

1. Log in at `/staff/login/`.
2. Open **Dashboard** to see live Day 1 / Day 2 attendee counts.
3. Open **Day controls** and turn on the day you want to accept attendance. Toggles auto-save; there is no Save button.
4. Open **Day 1 vouchers** or **Day 2 vouchers**:
   - Use **Generate** to create 100 new unique 6-digit codes.
   - Use **Print sheet** to print cuttable slips.
   - Use **Clear** only if you intentionally want to delete all vouchers and check-ins for that day.
5. Give one unused voucher slip to each attendee for that day.
6. Use the attendee lists and CSV exports if you need to verify records.
7. Use the ID badge generator for printing. Badges use the fixed `static/images/id.jpg` design; only the name is editable, and prefixes like `Ps.` remain with the first name.
8. Open **Completion certificates** to download or print certificates for attendees who completed both Day 1 and Day 2. Only staff can see this page. PNG and A4 landscape PDF downloads are available, and the print view puts one certificate on each landscape page.

> The Generate and Clear actions are POST-only buttons on the voucher page. Open the voucher page first, then use the buttons there.

---

## 2. Attendee

Attendees use their assigned username and the shared account password.

### Login

<https://jesustouch-ya2026.vercel.app/login/>

```text
Password: YA2026
```

Username examples come from the imported attendee sheet or the walk-in registration result.

### Main links

| Purpose | Link |
| --- | --- |
| Attendee login | <https://jesustouch-ya2026.vercel.app/login/> |
| Dashboard | <https://jesustouch-ya2026.vercel.app/dashboard/> |
| Mark Day 1 attendance | <https://jesustouch-ya2026.vercel.app/attendance/1/> |
| Mark Day 2 attendance | <https://jesustouch-ya2026.vercel.app/attendance/2/> |
| Attendee logout | <https://jesustouch-ya2026.vercel.app/logout/> |

### Attendee workflow

1. Log in with your username and password `YA2026`.
2. On the dashboard, confirm your displayed details:
   - `Username / First name`
   - `Full name`
   - `Zone / Congregation`
   - `Voucher used`
   - `Recorded at`
3. When staff opens the day, click the attendance button for that day.
4. Enter the 6-digit voucher code from your staff-issued slip.
5. After success, the dashboard shows the redeemed voucher and recorded time.
6. One voucher works for one day only and can be used only once.

---

## 3. Walk-in registration

Use this when someone is not in the imported attendee sheet. It creates or resets an attendee account using only two fields: **Name** and **Zone / Congregation**.

### Links

| Purpose | Link |
| --- | --- |
| Walk-in registration | <https://jesustouch-ya2026.vercel.app/register/walk-in/> |
| Attendee login after registration | <https://jesustouch-ya2026.vercel.app/login/> |
| Attendee dashboard | <https://jesustouch-ya2026.vercel.app/dashboard/> |

### Walk-in workflow

1. Open the walk-in registration page.
2. Enter the attendee’s full name and zone/congregation.
3. The system creates a username automatically and uses password `YA2026`.
4. Give the username and password `YA2026` to the attendee.
5. The attendee logs in at `/login/` and uses the dashboard to redeem a voucher.

If the same name and zone/congregation already exist, the system reuses that account and resets it to `YA2026`.

---

## Quick link list

```text
Home:              https://jesustouch-ya2026.vercel.app/
Staff login:       https://jesustouch-ya2026.vercel.app/staff/login/
Staff dashboard:   https://jesustouch-ya2026.vercel.app/staff/dashboard/
Attendee login:    https://jesustouch-ya2026.vercel.app/login/
Attendee dashboard:https://jesustouch-ya2026.vercel.app/dashboard/
Walk-in register:  https://jesustouch-ya2026.vercel.app/register/walk-in/
Day 1 vouchers:    https://jesustouch-ya2026.vercel.app/staff/days/1/vouchers/
Day 2 vouchers:    https://jesustouch-ya2026.vercel.app/staff/days/2/vouchers/
Day controls:      https://jesustouch-ya2026.vercel.app/staff/days/
ID badges:         https://jesustouch-ya2026.vercel.app/staff/ids/
Certificates:      https://jesustouch-ya2026.vercel.app/staff/certificates/
```
