import "@fontsource-variable/inter/index.css";
import "./globals.css";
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
