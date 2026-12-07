import "./globals.css";

export const metadata = {
  title: "AudioSense Industrial",
  description: "Plataforma de monitorización acústica industrial",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="es">
      <body>{children}</body>
    </html>
  );
}
