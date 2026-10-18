import { useCallback, useEffect, useState } from "react";

/** Tiny hash router: clips live under "#/" and "#/job/<id>", reels under "#/reels" and "#/reels/<id>". */
export type Route =
  | { name: "create" }
  | { name: "job"; id: string }
  | { name: "reels" }
  | { name: "reel"; id: string };

export function parseHash(hash: string): Route {
  const job = /^#\/job\/([a-f0-9]{12})$/.exec(hash);
  if (job) return { name: "job", id: job[1] };
  const reel = /^#\/reels\/([a-f0-9]{12})$/.exec(hash);
  if (reel) return { name: "reel", id: reel[1] };
  if (hash === "#/reels") return { name: "reels" };
  return { name: "create" };
}

export function routeHash(r: Route): string {
  switch (r.name) {
    case "job":
      return `#/job/${r.id}`;
    case "reel":
      return `#/reels/${r.id}`;
    case "reels":
      return "#/reels";
    default:
      return "#/";
  }
}

/** Which header section a route belongs to. */
export function routeSection(r: Route): "clips" | "reels" {
  return r.name === "reels" || r.name === "reel" ? "reels" : "clips";
}

export function useHashRoute(): [Route, (r: Route) => void] {
  const [route, setRoute] = useState<Route>(() => parseHash(window.location.hash));
  useEffect(() => {
    const onChange = () => setRoute(parseHash(window.location.hash));
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  const navigate = useCallback((r: Route) => {
    window.location.hash = routeHash(r);
  }, []);
  return [route, navigate];
}
