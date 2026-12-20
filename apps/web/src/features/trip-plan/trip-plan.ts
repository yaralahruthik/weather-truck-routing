import type { Assumptions, Criterion, Outcome } from "@/api/generated/model";
import type { Condition, RiskLevel } from "@/features/risk/risk";

export interface Place {
  name: string;
  lat: number;
  lon: number;
  /** An IANA name. */
  timeZone: string;
}

export interface Weather {
  windMph: number;
  gustMph: number | null;
  rainInPerHr: number;
  snowInPerHr: number;
}

export interface Checkpoint {
  lat: number;
  lon: number;
  milesFromStart: number;
  /** An ISO time in UTC. */
  eta: string;
  timeZone: string;
  /** Null means Unknown, along with the level. */
  weather: Weather | null;
  level: RiskLevel | null;
  causes: readonly Condition[];
  loadRuleApplied: boolean;
}

export interface RoutePoint {
  lat: number;
  lon: number;
  /** Driving time from the origin. */
  seconds: number;
}

export interface PlannedRoute {
  miles: number;
  seconds: number;
  /** An ISO time in UTC. */
  arrival: string;
  points: readonly RoutePoint[];
  checkpoints: readonly Checkpoint[];
  milesByLevel: Record<RiskLevel, number>;
  unknownMiles: number;
  averageRisk: number | null;
}

export interface Recommendation {
  outcome: Outcome;
  /** Indexes into the Trip's routes, best first. Empty when withheld. */
  ranking: readonly number[];
  /** What separated the best Route from the runner-up. */
  decidedBy: Criterion | null;
}

/** A planned Trip. Routes are listed fastest first. */
export interface TripPlan {
  origin: Place;
  destination: Place;
  /** An ISO time in UTC. */
  departure: string;
  loadWeight: number;
  routes: readonly PlannedRoute[];
  recommendation: Recommendation;
  routeSource: "live" | "demo";
  weatherSource: "live" | "simulated";
  assumptions: Assumptions;
}
