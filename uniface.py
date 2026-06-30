import os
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


class RetinaFace:
    def __init__(self):
        if not _insightface_available:
            raise ImportError("insightface is required for RetinaFace")
        self.app = FaceAnalysis(
            name="buffalo_sc",
            root=os.path.expanduser("~/.insightface"),
            providers=["CPUExecutionProvider"],
        )
        self.app.prepare(ctx_id=0, det_size=(640, 640))

    def detect(self, img):
        faces = self.app.get(img)
        return faces


class ArcFace:
    def __init__(self):
        if not _insightface_available:
            raise ImportError("insightface is required for ArcFace")
        self.app = FaceAnalysis(
            name="buffalo_sc",
            root=os.path.expanduser("~/.insightface"),
            providers=["CPUExecutionProvider"],
        )
        self.app.prepare(ctx_id=0, det_size=(640, 640))

    def get_normalized_embedding(self, img, landmarks=None):
        faces = self.app.get(img)
        if not faces:
            return None
        face = faces[0]
        emb = getattr(face, "normed_embedding", None) or getattr(face, "embedding", None)
        return emb


class MiniFASNet:
    def __init__(self):
        if not _insightface_available:
            raise ImportError("insightface is required for MiniFASNet")
        self.app = FaceAnalysis(
            name="buffalo_sc",
            root=os.path.expanduser("~/.insightface"),
            providers=["CPUExecutionProvider"],
        )
        self.app.prepare(ctx_id=0, det_size=(640, 640))

    def predict(self, img, bbox):
        faces = self.app.get(img)
        if not faces:
            return 0, 0.0
        best = max(faces, key=lambda f: f.det_score)
        score = float(best.det_score)
        label = 1 if score > 0.5 else 0
        return label, score


def compute_similarity(emb1, emb2, normalized=True):
    if emb1 is None or emb2 is None:
        return -1.0
    if normalized:
        return float(np.dot(emb1, emb2))
    e1 = emb1 / (l2_norm(emb1) + 1e-10)
    e2 = emb2 / (l2_norm(emb2) + 1e-10)
    return float(np.dot(e1, e2))
