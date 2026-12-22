# EduFlow reminders and reporting

## Receive your reminders in Gmail

1. Turn on Google 2-Step Verification and create an [App Password for EduFlow](https://myaccount.google.com/apppasswords).
2. Double-click **Setup-Gmail.cmd** in CAPSTONE while Docker is running. Enter the Gmail sender address. Choose **ALL** for registered parent addresses or press Enter to test only with your own registered address. Enter the App Password at the hidden prompt. Keep the private .env file out of source control.
3. Look for **[TEST] EduFlow Gmail reminders** in the sender's Gmail inbox or Spam folder. This sample lists current plans without personal information.
4. Register a parent with your real address. In **Admin → Enrolments** find a current paid booking and click **Send reminder**. In Gmail open **Review plans & pay** and sign in as that parent. The link uses localhost on this computer. The three-minute test is separate from the regular reminder seven days before expiry.
5. Use **Admin → Home → Remind parent** for custom messages. Check **Activity** for delivery status. Fictional demo addresses cannot receive Gmail. If you chose personal testing, run setup again and enter **ALL** when ready.

Start the app with `docker compose up -d --wait` for Gmail. The optional Mailpit override below replaces Gmail with local capture.

## Optional offline preview

[View the sample email layout](renewal-email.png) captured from a test booking.

Open [EduFlow](http://localhost:3001) and [Mailpit](http://localhost:8025) in separate tabs. The Mailpit setup keeps messages on this PC, including mail addressed to fictional demo families.

From the CAPSTONE folder, start or rebuild the demo and create a sample.

```powershell
docker compose -f compose.yaml -f compose.mailpit.yaml up -d --build --wait
docker compose -f compose.yaml -f compose.mailpit.yaml exec -T api python -m app.manage preview-renewal
```

The second command can be repeated on its own. It uses the newest current booking belonging to the shared demo parent and refuses external SMTP. It leaves the notification queue and parent preferences unchanged. If there is no current booking, make a simulated payment as the shared demo parent.

1. In EduFlow choose **Open demo workspace** and keep the **Parent** role selected.
2. In Mailpit open **[TEST] Continue EduFlow tuition next month?** for `parent@demo.invalid`. The HTML view shows the current plan and all active plans from Catalogue. Try the text view too.
3. Select **Review plans & pay**. If signed out, use the matching parent account or **Open demo workspace** for the shared demo parent. A different account cannot access the booking.
4. Choose a plan that covers every existing weekly class. **Continue to payment** creates a pending invoice. To preview only, close the review before this step. **Simulate payment** completes the demo renewal. Cancelling the pending invoice leaves the original term in place.

A renewal keeps the same class times. The next month starts at the previous end date even when paid early. Each successful payment keeps its own receipt. The original booking is marked completed and its classes continue under the new booking. A repeated click reopens the pending invoice. **Continue next month** and **Stop after this month** only record preferences.

## Test automatic and manual delivery

| Action | What to check |
| --- | --- |
| Make a new successful payment as a demo parent. | A payment update appears. After three minutes, look for **[TEST]** in Mailpit, a bell notice and renewal choices on Home. The worker checks every five seconds. |
| Open **Admin → Enrolments**, search by child, email or reference and select **Schedule 3-min test**. | The same test runs for a current booking. A repeat is available one minute after delivery. |
| Select **Send reminder** beside an active subscription. | The portal notice appears immediately. The queued email includes the plans and payment link. Check status on Enrolments. This replaces the scheduled reminder for the term. A repeat requires 24 hours and no reply. |
| Select **Admin → Home → Remind parent** or find a family in **Students**. | Choose a verified, enabled parent, write up to 500 characters and send. Check the parent's bell, Mailpit and **Activity → Recent parent emails**. A paid subscription is optional. |
| Select **WhatsApp draft** on a renewal. | Review the draft, select the correct recipient in WhatsApp and send manually. A localhost link works only on the host computer. |

Normal renewal notices run seven days before the end of a paid calendar month in Malaysia time. The demo timer is separate. Set `DEMO_PAYMENT_REMINDERS=false` to disable three-minute payment tests. Queued emails retry transient failures after 2, 4 and 8 minutes. A sent status means the SMTP server accepted the email. The portal notice remains available during a delivery failure.

If the inbox is empty, check the mail mode on Admin Home. Restart with both Compose files above if it does not say Mailpit. Refresh the portal after a few seconds. Creating a new reminder is necessary for old messages marked **not configured**. When using Telegram polling, recreating the API stops a manually launched worker. Start exactly one worker with `docker compose exec -d api python -m app.integrations` only if you use polling and no worker is running.

## Receive a real test in your own inbox

Keep demo role switching confined to localhost and use fictional student information. Register a parent with an actual inbox you control. In the private `.env`, use the following settings with your sender's STARTTLS SMTP credentials. Keep credentials out of Git and chat.

```dotenv
SMTP_HOST=your-provider-smtp-host
SMTP_PORT=587
SMTP_FROM=your-authorised-sender-address
SMTP_USER=your-smtp-username
SMTP_PASSWORD=your-provider-smtp-password
SMTP_TEST_RECIPIENT=your-registered-parent-email
PUBLIC_URL=http://localhost:3001
```

Use the base Compose file without the Mailpit override.

```powershell
docker compose -f compose.yaml up -d --build --wait api web
```

Send a fresh reminder to that parent. Check the inbox and spam folder. The test filter skips other recipients for tuition notifications. It never redirects another family's mail. Registration verification is separate. Fictional addresses ending in `.invalid` or `.test` cannot receive external mail. To return to local capture, run the first command under **See the email now**. For external access use a reachable HTTPS `PUBLIC_URL` and a separate non-demo deployment. Clear the test filter only when all intended families should receive email.

## Staff and IT walkthrough

- **Parent** sees FAQ, their own family and renewal choices. **Admin** maintains Knowledge base and searches families by student, parent or email.
- **Home** filters by student and month. Paid bookings use the payment month, unpaid bookings use the booking month and renewals use the end month. The seven-day count excludes demo tests. **Export meeting CSV** includes summary metrics, plan and seat breakdowns, bookings and expiring references for the selection.
- **Activity** accepts staff-only comments up to 280 characters with an optional EF reference. Only **Super admin** has the technical audit log and assistant usage report.
- **Super admin → Accounts** creates admin or parent accounts, edits names and eligible roles and removes or restores access. Use a verified address and give the password to the account holder privately. Email identity is fixed. Protected demo and super-admin accounts cannot be changed. Removing access retains family, payment and audit history.
- **Super admin → Activity → Reporting rates** accepts the provider's USD prices per million input, cached input and output tokens for each model. Set these from your company account. Select a month to see totals and the latest 100 signed-in turns by account, model and channel. The estimate applies current rates to all selected turns. It excludes anonymous guest chat, embeddings, missing usage and models without rates. Older total-only token counts cannot be split retrospectively. The report never shows question or answer text.

## Design assets

Milo was generated with the built-in imagegen tool. The app uses [the transparent WebP](../web/public/milo.webp) and the email embeds [a small PNG](../api/app/milo.png). The logo is [a separate SVG](../web/app/icon.svg).

<details><summary>Final mascot prompt</summary>

Use case: stylized-concept. Asset: a single original, high-end 3D character cutout for EduFlow, a Malaysian primary tuition app. Create a delightful flying robot kitten tutor. Oversized rounded white ceramic cat head, two little pointy kitten ears with lilac insets, deep midnight navy glossy digital faceplate with two bright cyan friendly happy oval eyes, tiny smiling mouth and subtle pink blush marks. Tiny compact floating white robot body with chunky indigo-purple joints and feet, a little teal scarf swept to the right, small gold four-point star badge, a tilted dark violet graduation mortarboard with a golden tassel. The paw on viewer's right is waving hi and the other hugs a small closed indigo schoolbook. Playful weightless pose, head slightly tilted, full body turns slightly toward viewer's left looking directly at us. Designer vinyl toy, beautifully rounded tactile materials, luminous rim, soft studio lighting, premium polished 3D render. One character only, bold and readable when small. Centered square composition tight with clear margin around entire silhouette. Truly transparent background, no ground, no shadow on ground, no text, no letters, no scenery, no additional elements or stickers.

</details>
