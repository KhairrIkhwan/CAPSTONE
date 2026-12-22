// Load the shared typeface and stylesheet once at the root of the app.
import "@fontsource-variable/inter/index.css";
import "./globals.css";
import "./eduflow.css";
// Metadata and shared document wrapper used by every route in the Next.js app.
export const metadata = {
  title: "EduFlow AI | Tuition portal",
  description: "Family tuition, weekly classes and payments",
};
export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
