import AuthGate from "./components/AuthGate";

// IndustrialApp se renderiza solo tras autenticacion, dentro de AuthGate.
export default function HomePage() {
  return <AuthGate />;
}
