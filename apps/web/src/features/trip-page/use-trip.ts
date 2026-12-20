import { useMemo } from "react";

import {
  useGetCorridorWeather,
  useGetSimulationOptions,
  useGetTripPlan,
} from "@/api/generated/api";
import type { GetCorridorWeatherParams, GetTripPlanParams } from "@/api/generated/model";
import { toPlanParams, type TripSearch } from "@/features/trip-form/search";
import { toTripPlan, toWeatherField } from "@/features/trip-plan/from-api";

/** Plans the Trip in the URL, then loads the weather around it for the heatmap. */
export function useTrip(search: TripSearch) {
  const params = toPlanParams(search);
  const planQuery = useGetTripPlan(params ?? ({} as GetTripPlanParams), {
    query: { enabled: params !== null },
  });
  const options = useGetSimulationOptions().data;

  const response = planQuery.data;
  const demo = options?.demoTrips.find(({ id }) => id === search.demoTrip);
  const originName = demo?.origin.label ?? search.from ?? "Origin";
  const destinationName = demo?.destination.label ?? search.to ?? "Destination";
  const loadWeight = params?.loadWeightLb ?? 0;
  const plan = useMemo(
    () =>
      response
        ? toTripPlan(response, { origin: originName, destination: destinationName }, loadWeight)
        : null,
    [response, originName, destinationName, loadWeight],
  );

  const weatherQuery = useGetCorridorWeather(
    response
      ? {
          points: response.corridorPoints,
          departure: response.departure,
          ...(response.corridorSignature && { signature: response.corridorSignature }),
          ...(response.sources.scenario && {
            scenario: response.sources.scenario,
            originLat: response.originLat,
            originLon: response.originLon,
            destinationLat: response.destinationLat,
            destinationLon: response.destinationLon,
          }),
        }
      : ({} as GetCorridorWeatherParams),
    { query: { enabled: response !== undefined } },
  );
  const field = useMemo(
    () => weatherQuery.data && toWeatherField(weatherQuery.data),
    [weatherQuery.data],
  );

  // The heatmap may lack the same readings. It goes second, to reuse what the plan has fetched.
  const checkWeatherAgain = async () => {
    const { isSuccess } = await planQuery.refetch();
    if (isSuccess) await weatherQuery.refetch();
  };

  return {
    isComplete: params !== null,
    planQuery,
    plan,
    weatherQuery,
    field,
    options,
    checkWeatherAgain,
  };
}
