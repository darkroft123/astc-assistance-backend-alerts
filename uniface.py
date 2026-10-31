import os
import tempfile
import numpy as np
import logging

logger = logging.getLogger(__name__)

os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"

try:
    from insightface.app import FaceAnalysis
    from numpy.linalg import norm as l2_norm
    _insightface_available = True
except ImportError:
    logger.warning("insightface not available, face recognition disabled")
    _insightface_available = False

# Global model instance (Singleton) to prevent loading models multiple times
_shared_app = None


def _resolve_model_root() -> str:
    """Resolve a writable or pre-populated directory for InsightFace models (safe for K8s UID 2000)."""
    candidates = [
        os.environ.get("INSIGHTFACE_ROOT"),
        "/app/.insightface",
        os.path.join(tempfile.gettempdir(), ".insightface"),
        os.path.expanduser("~/.insightface"),
    ]
    for candidate in candidates:
        if not candidate:
            continue
        # If pre-populated models exist, use immediately
        if os.path.isdir(os.path.join(candidate, "models", "buffalo_sc")):
            return candidate
        try:
            os.makedirs(candidate, exist_ok=True)
            if os.access(candidate, os.W_OK):
                return candidate
        except OSError:
            continue
    fallback = os.path.join(tempfile.gettempdir(), ".insightface")
    os.makedirs(fallback, exist_ok=True)
    return fallback


def get_shared_app():
    global _shared_app
    if _shared_app is None:
        if not _insightface_available:
            raise ImportError("insightface is required")
        model_root = _resolve_model_root()
        logger.info(f"Loading InsightFace buffalo_sc from root={model_root}")
        _shared_app = FaceAnalysis(
            name="buffalo_sc",
            root=model_root,
            providers=["CPUExecutionProvider"],
        )
        _shared_app.prepare(ctx_id=0, det_size=(640, 640))
    return _shared_app


class RetinaFace:
    def __init__(self):
        self.app = get_shared_app()

    def detect(self, img):
        faces = self.app.get(img)
        return faces


class ArcFace:
    def __init__(self):
        self.app = get_shared_app()

    def get_normalized_embedding(self, img, landmarks=None, face=None):
        if face is None:
            faces = self.app.get(img)
            if not faces:
                return None
            face = max(faces, key=lambda f: float(getattr(f, "det_score", 0.0)))
        emb = getattr(face, "normed_embedding", None)
        if emb is None:
            emb = getattr(face, "embedding", None)
        return emb


class MiniFASNet:
    def __init__(self):
        self.app = get_shared_app()

    def predict(self, img, bbox=None, faces=None):
        if faces is None:
            faces = self.app.get(img)
        if not faces:
            return 0, 0.0
        best = max(faces, key=lambda f: float(getattr(f, "det_score", 0.0)))
        score = float(getattr(best, "det_score", 0.0))
        label = 1 if score >= 0.50 else 0
        return label, score


def compute_similarity(emb1, emb2, normalized=True):
    if emb1 is None or emb2 is None:
        return -1.0
    if normalized:
        return float(np.dot(emb1, emb2))
    e1 = emb1 / (l2_norm(emb1) + 1e-10)
    e2 = emb2 / (l2_norm(emb2) + 1e-10)
    return float(np.dot(e1, e2))
