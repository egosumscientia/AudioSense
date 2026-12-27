import "./globals.css";

export const metadata = {
  title: "AudioSense Industrial",
  description: "Plataforma de monitorización acústica industrial",
};

export const viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: "#020617",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="es">
      <body>{children}</body>
    </html>
  );
}
