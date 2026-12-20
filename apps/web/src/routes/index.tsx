import { createFileRoute } from "@tanstack/react-router";

import { tripSearchSchema } from "@/features/trip-form/search";
import { TripPage } from "@/features/trip-page/trip-page";

export const Route = createFileRoute("/")({
  validateSearch: tripSearchSchema,
  component: TripPage,
});
