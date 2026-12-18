import type { Row } from './grid'

export type Listing = { items: Row[]; next_cursor: string | null; available?: boolean; data_status?: string; sources_changed?: boolean; can_manage_projects?: boolean; source_counts?: Record<string, number>; job_counts?: Record<string, number>; source_scope?: string; partial?: boolean }

export async function api<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch('/api/v1' + path, {
    credentials: 'same-origin', ...options,
    headers: { ...(options?.body && typeof options.body === 'string' ? { 'Content-Type': 'application/json' } : {}),
      ...options?.headers },
  })
  if (!response.ok) {
    const codes: Record<string, string> = {
      INSTRUCTION_TEST_UNAVAILABLE: "cortex.api.syntheticTestCouldNotBeCompletedCheckModelAssignment",
      MODEL_PROBE_UNAVAILABLE: "cortex.api.theSmallModelTestCouldNotBeVerified",
      SPECIALIST_PROFILE_CONFLICT: "cortex.api.profileVersionChangedRefreshAndTryAgain",
      SPECIALIST_SELECTOR_CONFLICT: "cortex.api.anotherEnabledExpertAtTheSamePriorityOverlapsThis",
      SPECIALIST_PROFILE_INVALID: "cortex.api.checkTheProfileNameTechnologySourceAndObjectSelection",
      MODEL_CATALOG_UNAVAILABLE: "cortex.api.gatewayModelListCouldNotBeRetrievedCheckConnection",
      MODEL_ASSIGNMENT_UNAVAILABLE: "cortex.api.chooseAnAccessibleModelWithVerifiedCapabilityForThis",
      MODEL_EFFORT_UNSUPPORTED: "cortex.api.selectedModelDoesNotSupportThisEffortLevel",
      BUILD_MODEL_ROLES_INVALID: "cortex.api.selectDifferentModelsForSynthesisAndIndependentVerification",
      BUILD_SOURCE_LIMIT: "cortex.api.aProjectMustHave1To512ActiveSources",
      BUILD_MODEL_POLICY_REQUIRED: "cortex.api.completeTheLitellmConnectionAndExpertModelAssignmentsIn",
      SCAN_IN_PROGRESS: "cortex.api.aScanIsRunningForThisProjectTrackProgress",
      SCAN_RESUME_CONFLICT: "cortex.api.aNewerScanIsRunningOrHasCompletedFor",
      BUILD_IDEMPOTENCY_CONFLICT: "cortex.api.thisScanRequestWasAlreadyRecordedWithADifferent",
      IMPORT_RESOURCE_LIMIT: "cortex.api.theFileExceedsTheUploadSizeLimit",
      ORACLE_TARGET_REGISTRY_INVALID: "cortex.api.theApprovedOracleTargetConfigurationCouldNotBeRead",
      ORACLE_TARGET_REJECTED: "cortex.api.oracleTargetDoesNotMatchTheApprovedProjectOr",
      ORACLE_TARGET_UNRESOLVED: "cortex.api.theApprovedOracleTargetNameCouldNotBeResolved",
      ORACLE_SNAPSHOT_UNAVAILABLE: "cortex.api.noVerifiedSnapshotFoundForTheSelectedOracleSource",
      ORACLE_SNAPSHOT_INTEGRITY_FAILED: "cortex.api.oracleSnapshotIntegrityCouldNotBeVerified",
      ORACLE_PROFILE_CHANGED: "cortex.api.oracleProfileOrTrustedTargetVersionChangedReverifyThe",
      ORACLE_PROFILE_LABEL_CONFLICT: "cortex.api.theSameProfileNameIsAlreadyInUseFor",
      ORACLE_PROFILE_INVALID: "cortex.api.checkTheApprovedTargetAndCredentialSelection",
      ORACLE_SCOPE_OVERLAP: "cortex.api.selectedObjectScopeOverlapsAnotherLiveSourceOnThe",
      ORACLE_SCOPE_INVALID: "cortex.api.invalidSchemaObjectTypeOrFullObjectName",
      ORACLE_AUTH_REJECTED: "cortex.api.oracleRejectedAuthentication",
      ORACLE_METADATA_DENIED: "cortex.api.oracleDeniedMetadataReadPermission",
      ORACLE_CONNECTION_FAILED: "cortex.api.theApprovedOracleConnectionFailedCheckNetworkAndProfile",
      ORACLE_NETWORK_ENCRYPTION_REQUIRED: "cortex.api.oracleTargetRequiresNativeNetworkEncryptionTheManagementDriver",
      ORACLE_TIMEOUT: "cortex.api.oracleMetadataCheckTimedOut",
      SECRET_UNAVAILABLE: "cortex.api.approvedCredentialsForTheProfileWereNotFoundOn",
      VERSION_CONFLICT: "cortex.api.theRecordChangedRefreshAndTryAgain",
      ANALYSIS_CONTINUATION_POLICY_REQUIRED: "cortex.api.increaseBuildBudgetWithTheSameModelSettingsTo",
      ANALYSIS_CONTINUATION_UNAVAILABLE: "cortex.api.noBudgetDeferredBuildWasFoundForThisCandidate",
      ANALYSIS_CONTINUATION_ARTIFACT_INVALID: "cortex.api.candidatePackageIntegrityAtTheResumePointCouldNot",
      PACKAGE_ENRICHMENT_BLOCKED: "cortex.api.packageCannotBeApprovedBecauseSemanticAnalysisOrThe",
    }
    const code = await response.json().then(body => body?.error?.code).catch(() => undefined)
    const messages: Record<number, string> = {
      401: "cortex.api.sessionCouldNotBeVerified",
      403: "cortex.api.localRequestCouldNotBeVerified",
      409: "cortex.api.theRecordChangedRefreshAndTryAgain",
      422: "cortex.api.inputOrConnectionCouldNotBeVerified",
      503: "cortex.api.serviceIsCurrentlyUnavailable",
    }
    throw new Error((typeof code === 'string' && Object.hasOwn(codes, code) ? codes[code] : messages[response.status])
      ?? "cortex.api.theOperationCouldNotBeCompleted")
  }
  return response.json() as Promise<T>
}

export function queryPath(route: string, values: Record<string, string>) {
  return route + '?' + new URLSearchParams(values).toString()
}
