"""SCRFD-500MF 얼굴·5점 검출을 기존 YuNet 얼굴 배열 형식으로 변환한다.

반환 배열: x, y, w, h, 눈 2점, 코, 입꼬리 2점, 검출 점수 (15개).
같은 형식을 쓰면 ArcFace 정렬·가림 검사·D435 깊이 판정을 유지할 수 있다.
"""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np


class SCRFDDetector:
    def __init__(self, model_path: Path, score_threshold: float = 0.5, input_size: int = 640):
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.log_severity_level = 3
        options.intra_op_num_threads = 4
        # Windows의 한글 경로에서도 모델을 열 수 있게 파일 내용으로 세션을 만든다.
        self.session = ort.InferenceSession(Path(model_path).read_bytes(), options,
                                            providers=["CPUExecutionProvider"])
        self.input_name = self.session.get_inputs()[0].name
        self.output_names = [item.name for item in self.session.get_outputs()]
        if len(self.output_names) != 9:
            raise ValueError("SCRFD 5점 모델의 출력 9개가 필요합니다")
        self.input_size = input_size
        self.score_threshold = score_threshold
        self.nms_threshold = 0.4
        self.frame_size = (640, 480)
        self._center_cache: dict[tuple[int, int], np.ndarray] = {}

    def setInputSize(self, size):
        self.frame_size = tuple(size)

    def setScoreThreshold(self, threshold):
        self.score_threshold = float(threshold)

    def _centers(self, stride: int, count: int) -> np.ndarray:
        key = (stride, count)
        if key not in self._center_cache:
            side = self.input_size // stride
            anchors = count // (side * side)
            if anchors not in (1, 2) or anchors * side * side != count:
                raise ValueError("SCRFD 앵커 구성을 해석할 수 없습니다")
            grid = np.stack(np.mgrid[:side, :side][::-1], axis=-1).reshape(-1, 2)
            self._center_cache[key] = np.repeat(grid, anchors, axis=0).astype(np.float32) * stride
        return self._center_cache[key]

    def detect(self, frame):
        height, width = frame.shape[:2]
        ratio = min(self.input_size / width, self.input_size / height)
        scaled_w, scaled_h = int(width * ratio), int(height * ratio)
        canvas = np.zeros((self.input_size, self.input_size, 3), dtype=np.uint8)
        canvas[:scaled_h, :scaled_w] = cv2.resize(frame, (scaled_w, scaled_h))
        blob = cv2.dnn.blobFromImage(canvas, 1 / 128, (self.input_size, self.input_size),
                                     (127.5, 127.5, 127.5), swapRB=True)
        outputs = self.session.run(self.output_names, {self.input_name: blob})

        faces = []
        boxes = []
        scores = []
        for level, stride in enumerate((8, 16, 32)):
            confidence = np.asarray(outputs[level]).reshape(-1)
            distances = np.asarray(outputs[level + 3]).reshape(-1, 4)
            keypoints = np.asarray(outputs[level + 6]).reshape(-1, 5, 2)
            if not (len(confidence) == len(distances) == len(keypoints)):
                raise ValueError("SCRFD 점수·상자·5점 출력 크기가 다릅니다")
            selected = np.flatnonzero(confidence >= self.score_threshold)
            if not len(selected):
                continue
            centers = self._centers(stride, len(confidence))[selected]
            d = distances[selected] * stride
            x1 = np.clip((centers[:, 0] - d[:, 0]) / ratio, 0, width)
            y1 = np.clip((centers[:, 1] - d[:, 1]) / ratio, 0, height)
            x2 = np.clip((centers[:, 0] + d[:, 2]) / ratio, 0, width)
            y2 = np.clip((centers[:, 1] + d[:, 3]) / ratio, 0, height)
            points = (centers[:, None, :] + keypoints[selected] * stride) / ratio
            points[:, :, 0] = np.clip(points[:, :, 0], 0, width - 1)
            points[:, :, 1] = np.clip(points[:, :, 1], 0, height - 1)
            for i, index in enumerate(selected):
                box = [int(x1[i]), int(y1[i]), max(1, int(x2[i]) - int(x1[i])),
                       max(1, int(y2[i]) - int(y1[i]))]
                boxes.append(box)
                scores.append(float(confidence[index]))
                faces.append([*box, *points[i].reshape(-1), float(confidence[index])])

        if not faces:
            return 1, None
        kept = np.asarray(cv2.dnn.NMSBoxes(boxes, scores, self.score_threshold,
                                          self.nms_threshold)).reshape(-1)
        if not len(kept):
            return 1, None
        return 1, np.asarray([faces[int(index)] for index in kept], dtype=np.float32)
