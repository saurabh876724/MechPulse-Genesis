import { Link } from "react-router-dom";

export function NotFoundPage() {
  return (
    <div className="flex flex-col items-center justify-center gap-2 py-24 text-center">
      <p className="text-4xl font-semibold text-mist-100">404</p>
      <p className="text-sm text-mist-500">This page does not exist in MechPulse AI.</p>
      <Link to="/" className="mt-2 text-xs text-accent-400 hover:underline">
        Back to Overview
      </Link>
    </div>
  );
}
