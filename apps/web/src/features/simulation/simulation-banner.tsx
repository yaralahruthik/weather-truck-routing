import { TriangleAlert } from "lucide-react";

interface SimulationBannerProps {
  /** Missing while the list of scenarios loads. */
  scenarioName: string | undefined;
  hasDemoRoutes: boolean;
}

/** Cannot be dismissed, so that simulated weather is never taken for a forecast. */
export function SimulationBanner({ scenarioName, hasDemoRoutes }: SimulationBannerProps) {
  return (
    <p
      role="note"
      className="flex items-start gap-2 bg-[#f3c53c] px-4 py-2 text-sm text-[#14212b] sm:items-center"
    >
      <TriangleAlert className="mt-0.5 size-4 shrink-0 sm:mt-0" aria-hidden="true" />
      <span>
        <strong>Simulated weather, not a forecast.</strong>{" "}
        {scenarioName && `Scenario: ${scenarioName.toLowerCase()}.`}{" "}
        {hasDemoRoutes && "Routes are illustrative and not for navigation."}
      </span>
    </p>
  );
}
