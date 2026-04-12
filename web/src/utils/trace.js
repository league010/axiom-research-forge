const TRACE_SUFFIX_PATTERN = /\.(log|stdout|txt)$/i;

const normalizeText = (value) => String(value || "").trim();

const normalizeScenarioNames = (scenarioNames) =>
  [
    ...new Set(
      (Array.isArray(scenarioNames) ? scenarioNames : [scenarioNames])
        .map((item) => normalizeText(item))
        .filter(Boolean)
    ),
  ].sort(
    (left, right) => right.length - left.length
  );

const stripTraceSuffix = (value) => normalizeText(value).replace(TRACE_SUFFIX_PATTERN, "");

export function parseTraceIdentifier(traceId, knownScenarioNames = []) {
  const rawId = normalizeText(traceId);

  if (!rawId) {
    return {
      rawId: "",
      normalizedPath: "",
      scenarioName: "",
      traceName: "",
      canonicalId: "",
    };
  }

  const normalizedPath = rawId.replace(/\\/g, "/").replace(/\/+/g, "/");
  const normalizedScenarios = normalizeScenarioNames(knownScenarioNames);

  let scenarioName = "";
  let traceName = "";

  for (const candidate of normalizedScenarios) {
    const candidatePrefix = `${candidate}/`;
    const candidateSegment = `/${candidate}/`;

    if (normalizedPath.startsWith(candidatePrefix)) {
      scenarioName = candidate;
      traceName = normalizedPath.slice(candidatePrefix.length);
      break;
    }

    const segmentIndex = normalizedPath.lastIndexOf(candidateSegment);
    if (segmentIndex !== -1) {
      scenarioName = candidate;
      traceName = normalizedPath.slice(segmentIndex + candidateSegment.length);
      break;
    }
  }

  const normalizedSegments = normalizedPath.split("/").filter(Boolean);

  if (!traceName) {
    if (!scenarioName && normalizedSegments.length === 2) {
      scenarioName = normalizedSegments[0];
      traceName = normalizedSegments[1];
    } else {
      traceName = normalizedSegments[normalizedSegments.length - 1] || rawId;
    }
  }

  const traceSegments = String(traceName || "")
    .split("/")
    .filter(Boolean);
  const finalTraceName = stripTraceSuffix(
    traceSegments[traceSegments.length - 1] || traceName || rawId
  );
  const canonicalId =
    scenarioName && finalTraceName ? `${scenarioName}/${finalTraceName}` : rawId;

  return {
    rawId,
    normalizedPath,
    scenarioName,
    traceName: finalTraceName,
    canonicalId,
  };
}

export function toCanonicalTraceId(
  traceId,
  { knownScenarioNames = [], fallbackScenarioName = "" } = {}
) {
  const parsedTrace = parseTraceIdentifier(traceId, knownScenarioNames);
  const scenarioName =
    parsedTrace.scenarioName || normalizeText(fallbackScenarioName);

  if (scenarioName && parsedTrace.traceName) {
    return `${scenarioName}/${parsedTrace.traceName}`;
  }

  return parsedTrace.rawId;
}
