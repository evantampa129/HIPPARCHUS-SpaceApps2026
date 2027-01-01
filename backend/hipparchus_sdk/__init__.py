"""hipparchus_sdk: a thin, typed, read-only client for the candidate evidence.

    from hipparchus_sdk import RemoteClient, OfflineClient
    with RemoteClient("http://127.0.0.1:8000") as c:
        for cand in c.list_candidates().candidates:
            print(cand.describe())
    OfflineClient().get_candidate("hc-...")      # same types, read from the stored evidence files

Candidates are never discoveries and the nominal significance is not a probability (see hipparchus_sdk.types).
"""

from hipparchus_sdk.client import ApiError, NotFound, RemoteClient
from hipparchus_sdk.offline import OfflineClient
from hipparchus_sdk.provenance import ProvenanceMismatch, candidate_manifest
from hipparchus_sdk.types import (
                                  CandidateDetail,
                                  CandidateList,
                                  CandidateSummary,
                                  ContractViolation,
                                  CutoutList,
                                  CutoutRef,
                                  Measurement,
                                  Provenance,
                                  Status,
                                  format_significance,
)

__version__ = "0.1.0"
CONTRACT = "candidates/1"   # bump when a wire field is removed or changes meaning

__all__ = [
                                  "CONTRACT",
                                  "ApiError",
                                  "CandidateDetail",
                                  "CandidateList",
                                  "CandidateSummary",
                                  "ContractViolation",
                                  "CutoutList",
                                  "CutoutRef",
                                  "Measurement",
                                  "NotFound",
                                  "OfflineClient",
                                  "Provenance",
                                  "ProvenanceMismatch",
                                  "RemoteClient",
                                  "Status",
                                  "__version__",
                                  "candidate_manifest",
                                  "format_significance",
]
