import AuthGate from "./components/AuthGate";
import IndustrialApp from "./components/industrial/IndustrialApp";

// IndustrialApp se renderiza solo tras autenticacion, dentro de AuthGate.
export default function HomePage() {
  return <AuthGate />;
}
