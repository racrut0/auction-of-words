import { request } from "./account.js";

export function listMatchReports(token, offset, signal) {
  return request(`/match-reports?offset=${offset}`, { token, signal });
}

export function getMatchReport(token, matchId, signal) {
  return request(`/match-reports/${matchId}`, { token, signal, asText: true });
}
