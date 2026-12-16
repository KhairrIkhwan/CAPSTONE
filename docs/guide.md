# User guide

The demo shares fictional records with anyone who can reach it. Use invented names and test data. Never put card details, identity numbers or medical information in chat. The centre must approve any actual policy or fee.

## Families

1. The local demo opens as Nadia. To create a separate parent profile, choose **Sign out**, then **Register as a parent**. Outside the demo, follow the verification email before signing in.
2. Choose **My children** and **Add child**. Enter the child’s name and primary school year. Use one profile for each child.
3. Select **Enrol in classes**. Choose subjects and lesson times. Compare the package limit and monthly charge before selecting **Review booking**. All schedules use Malaysia time. **Confirm and continue** reserves the selected seats.
4. Open **Payments** to find any booking awaiting payment. In the offline demo use **Simulate payment**. A centre with Stripe sandbox credentials will send you to hosted Checkout. Use test details only on Stripe’s site. If status remains pending, choose **Refresh** and contact staff with the booking reference before attempting payment again.
5. Open the paid record and select **Download receipt**. Check **Schedule** for upcoming lessons. To cancel an unpaid booking, open its details and choose the cancellation action. Staff handle refund requests separately.

### Booking through chat

Open **AI assistant**. Try “Register Aida, Year 5” followed by “Matematik dan Sains pakej Basic”. If multiple class times match, respond with the option number. Read the proposed profile, subjects, timetable and amount. Change the plan by typing “Change to Plus” or use **Confirm booking**. Only the latest proposal works. If it expires, request a new review.

| Message | Result |
| --- | --- |
| Jadual Matematik Darjah 3 | Available lesson times and seats |
| Berapa harga pakej Basic? | Current monthly plans and fees |
| What is the refund policy? | Guidance with source references |
| Semak bayaran saya | Your family’s booking status |
| /cancel | Discards the current draft and leaves existing bookings in place |
| /support I need to change my lesson time | Sends a request to staff, who reply through Notifications |

To use Telegram after the centre connects a bot, open **Settings**, link the private chat and press Start within five minutes. Continue the draft in either channel. Confirm with the inline button and follow the payment link. Only notifications created after linking are sent to Telegram; earlier notifications stay in the portal. Disconnect through Settings if you change accounts. Reconnecting starts a new notification window.

## Centre staff

Use **Demo workspace** to switch to the admin role in the demo. In an operational environment, sign in to an individual staff account.

- **Students** links a child to the correct parent. Verify the family before editing a profile.
- **Catalogue** manages subjects, weekly classes and plans. Set the tutor, timetable, school year and capacity. Check that each plan allows the intended subjects. A changed quote requires a new confirmation.
- **Home** shows current enrolments and payments. Use **Refresh** after checkout. Compare the same reference across the dashboard and Payments. Complete a confirmed enrolment only after its teaching period ends.
- **Knowledge base** accepts a note, a text-based PDF up to 5 MB and 100 pages, UTF-8 text or Markdown. Only publish material intended for families. Select **Add source**, then test a question and inspect the cited text. Remove outdated guides. Use **Reindex** after an embedding change.
- **Support** lists parent questions. Enter a reply to send a notification. **Activity** shows assistant timings and audit records.
- **Accounts** is available to super administrators. Confirm a person’s identity through centre procedures before granting access. The application blocks promotion of a family account with student records.

If storage becomes unavailable, wait and refresh the record. After an interrupted confirmation, check **Enrolments** before creating another request. If a seat is no longer available, select a new class. Escalate unresolved billing disputes to staff using the reference. Operators can consult the [recovery procedures](operations.md).
