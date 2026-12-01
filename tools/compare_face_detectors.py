"""Compare YuNet and SCRFD on the same camera frame; save numeric CSV and opt-in captures.

This measures face detection only. It does not assess identity or liveness.
"""
from __future__ import annotations

import argparse
import csv
import json
import time
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parent if SCRIPT_DIR.name == "tools" else SCRIPT_DIR
DEFAULT_YUNET = ROOT / "models" / "face_detection_yunet_2026may.onnx"
DEFAULT_SCRFD = ROOT / "models" / "scrfd_500m.onnx"
FIELDS = ["run_id", "timestamp", "frame", "camera", "condition", "ground_truth_count",
          "detector", "count", "latency_ms", "frame_fps", "boxes_json", "scores_json", "capture"]


class YuNet:
    name = "YuNet"

    def __init__(self, model: Path, threshold: float):
        if not model.is_file():
            raise FileNotFoundError(f"YuNet 모델이 없습니다: {model}")
        self.detector = cv2.FaceDetectorYN.create("ONNX", model.read_bytes(), b"", (640, 480), threshold, 0.3, 5000)

    def detect(self, frame):
        height, width = frame.shape[:2]
        self.detector.setInputSize((width, height))
        _, faces = self.detector.detect(frame)
        if faces is None:
            return []
        return [([int(v) for v in (x, y, x + w, y + h)], float(score))
                for x, y, w, h, *rest in faces for score in [rest[-1]]]


class SCRFD:
    name = "SCRFD"

    def __init__(self, model: Path, threshold: float, input_size: int = 640):
        if not model.is_file():
            raise FileNotFoundError(f"SCRFD ONNX 모델이 없습니다: {model}")
        try:
            import onnxruntime as ort
        except ImportError as exc:
            raise RuntimeError("onnxruntime 패키지가 필요합니다") from exc
        self.session = ort.InferenceSession(str(model), providers=["CPUExecutionProvider"])
        self.input_name = self.session.get_inputs()[0].name
        self.output_names = [item.name for item in self.session.get_outputs()]
        self.threshold = threshold
        self.input_size = input_size
        if len(self.output_names) not in (6, 9, 10, 15):
            raise ValueError(f"지원하지 않는 SCRFD 출력 구성: {len(self.output_names)}개")

    def detect(self, frame):
        height, width = frame.shape[:2]
        ratio = min(self.input_size / width, self.input_size / height)
        scaled_w, scaled_h = int(width * ratio), int(height * ratio)
        canvas = np.zeros((self.input_size, self.input_size, 3), dtype=np.uint8)
        canvas[:scaled_h, :scaled_w] = cv2.resize(frame, (scaled_w, scaled_h))
        blob = cv2.dnn.blobFromImage(canvas, 1 / 128, (self.input_size, self.input_size),
                                     (127.5, 127.5, 127.5), swapRB=True)
        outputs = self.session.run(self.output_names, {self.input_name: blob})
        levels = len(outputs) // 2 if len(outputs) in (6, 10) else len(outputs) // 3
        strides = (8, 16, 32, 64, 128)[:levels]
        boxes, scores = [], []
        for level, stride in enumerate(strides):
            confidence = np.asarray(outputs[level]).reshape(-1)
            distances = np.asarray(outputs[level + levels]).reshape(-1, 4)
            if len(confidence) != len(distances):
                raise ValueError("SCRFD 점수와 상자 출력 크기가 다릅니다")
            anchors_per_cell = len(confidence) // ((self.input_size // stride) ** 2)
            if anchors_per_cell not in (1, 2):
                raise ValueError("SCRFD 앵커 구성을 해석할 수 없습니다")
            grid = np.stack(np.mgrid[:self.input_size // stride, :self.input_size // stride][::-1], axis=-1)
            centers = np.repeat(grid.reshape(-1, 2), anchors_per_cell, axis=0) * stride
            for idx in np.where(confidence >= self.threshold)[0]:
                cx, cy = centers[idx]
                left, top, right, bottom = distances[idx] * stride
                x1, y1 = max(0, (cx - left) / ratio), max(0, (cy - top) / ratio)
                x2, y2 = min(width, (cx + right) / ratio), min(height, (cy + bottom) / ratio)
                boxes.append([int(x1), int(y1), int(x2), int(y2)])
                scores.append(float(confidence[idx]))
        if not boxes:
            return []
        xywh = [[x1, y1, max(1, x2 - x1), max(1, y2 - y1)] for x1, y1, x2, y2 in boxes]
        keep = cv2.dnn.NMSBoxes(xywh, scores, self.threshold, 0.4)
        return [(boxes[int(idx)], scores[int(idx)]) for idx in np.asarray(keep).reshape(-1)]


class Camera:
    def __init__(self, kind: str, index: int):
        self.kind = kind
        if kind == "d435":
            try:
                import pyrealsense2 as rs
            except ImportError as exc:
                raise RuntimeError("D435를 사용하려면 pyrealsense2가 필요합니다") from exc
            self.rs = rs
            self.pipeline = rs.pipeline()
            config = rs.config()
            config.enable_stream(rs.stream.color, 640, 480, rs.format.bgr8, 30)
            self.pipeline.start(config)
        else:
            self.cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            if not self.cap.isOpened():
                raise RuntimeError(f"카메라 {index}을 열지 못했습니다")

    def read(self):
        if self.kind == "d435":
            frame = self.pipeline.wait_for_frames(5000).get_color_frame()
            return np.asanyarray(frame.get_data()) if frame else None
        ok, frame = self.cap.read()
        return frame if ok else None

    def close(self):
        if self.kind == "d435":
            self.pipeline.stop()
        else:
            self.cap.release()


def draw(frame, detections, title: str, latency: float, color):
    shown = frame.copy()
    for (x1, y1, x2, y2), score in detections:
        cv2.rectangle(shown, (x1, y1), (x2, y2), color, 2)
        cv2.putText(shown, f"{score:.2f}", (x1, max(22, y1 - 8)), cv2.FONT_HERSHEY_SIMPLEX, .6, color, 2)
    cv2.rectangle(shown, (0, 0), (shown.shape[1], 42), (30, 30, 30), -1)
    cv2.putText(shown, f"{title}: {len(detections)} faces, {latency:.1f} ms", (12, 28),
                cv2.FONT_HERSHEY_SIMPLEX, .75, (255, 255, 255), 2)
    return shown


def run(args):
    yunet = YuNet(args.yunet_model, args.yunet_threshold)
    scrfd = SCRFD(args.scrfd_model, args.scrfd_threshold)
    run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
    out = args.output / run_id
    out.mkdir(parents=True, exist_ok=False)
    (out / "metadata.json").write_text(json.dumps({"camera": args.camera, "condition": args.condition,
        "yunet_model": str(args.yunet_model), "scrfd_model": str(args.scrfd_model),
        "yunet_threshold": args.yunet_threshold, "scrfd_threshold": args.scrfd_threshold,
        "note": "원본 프레임은 c 키를 누른 경우에만 저장"}, ensure_ascii=False, indent=2), encoding="utf-8")
    camera = Camera(args.camera, args.camera_index)
    truth = "unknown"
    previous = time.perf_counter()
    frame_no = 0
    try:
        with (out / "detections.csv").open("w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.DictWriter(handle, FIELDS)
            writer.writeheader()
            while True:
                frame = camera.read()
                if frame is None:
                    raise RuntimeError("카메라 프레임을 받지 못했습니다")
                frame_no += 1
                now = time.perf_counter()
                fps = 1 / max(now - previous, 1e-6)
                previous = now
                results = []
                for detector in (yunet, scrfd):
                    start = time.perf_counter()
                    detections = detector.detect(frame)
                    results.append((detector.name, detections, (time.perf_counter() - start) * 1000))
                left = draw(frame, results[0][1], "YuNet", results[0][2], (60, 220, 60))
                right = draw(frame, results[1][1], "SCRFD", results[1][2], (80, 180, 255))
                view = np.hstack((left, right))
                cv2.putText(view, f"frame {frame_no} | GT {truth} | {fps:.1f} FPS | c capture, 0-2 truth, q quit",
                            (12, view.shape[0] - 14), cv2.FONT_HERSHEY_SIMPLEX, .55, (255, 255, 255), 2)
                cv2.imshow("Face detector comparison", view)
                key = cv2.waitKey(1) & 0xFF
                if key in (ord("0"), ord("1"), ord("2")):
                    truth = chr(key)
                captured = ""
                if key == ord("c"):
                    captured = f"frame_{frame_no:06d}.png"
                    ok, encoded = cv2.imencode(".png", view)
                    if not ok:
                        raise RuntimeError("캡처 PNG를 만들지 못했습니다")
                    encoded.tofile(str(out / captured))  # OpenCV imwrite can fail on Korean Windows paths.
                for name, detections, latency in results:
                    writer.writerow({"run_id": run_id, "timestamp": datetime.now().isoformat(timespec="milliseconds"),
                        "frame": frame_no, "camera": args.camera, "condition": args.condition,
                        "ground_truth_count": truth, "detector": name, "count": len(detections),
                        "latency_ms": f"{latency:.3f}", "frame_fps": f"{fps:.3f}",
                        "boxes_json": json.dumps([box for box, _ in detections]),
                        "scores_json": json.dumps([round(score, 5) for _, score in detections]),
                        "capture": captured})
                if frame_no % 30 == 0:
                    handle.flush()
                if key == ord("q") or (args.max_frames and frame_no >= args.max_frames):
                    break
    finally:
        camera.close()
        cv2.destroyAllWindows()
    print(f"Saved: {out}")


def main():
    parser = argparse.ArgumentParser(description="YuNet/SCRFD 동일 프레임 얼굴 검출 비교")
    parser.add_argument("--camera", choices=("d435", "usb"), default="d435")
    parser.add_argument("--camera-index", type=int, default=0)
    parser.add_argument("--yunet-model", type=Path, default=DEFAULT_YUNET)
    parser.add_argument("--scrfd-model", type=Path, default=DEFAULT_SCRFD)
    parser.add_argument("--yunet-threshold", type=float, default=.9)
    parser.add_argument("--scrfd-threshold", type=float, default=.5)
    parser.add_argument("--condition", default="unlabeled", help="예: light_on_near")
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "face_comparison")
    parser.add_argument("--max-frames", type=int, default=0)
    parser.add_argument("--self-test", action="store_true", help="카메라 없이 두 모델의 빈 프레임 추론 확인")
    args = parser.parse_args()
    if args.self_test:
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        for detector in (YuNet(args.yunet_model, args.yunet_threshold),
                         SCRFD(args.scrfd_model, args.scrfd_threshold)):
            start = time.perf_counter()
            result = detector.detect(frame)
            print(f"{detector.name}: {len(result)} faces, {(time.perf_counter() - start) * 1000:.1f} ms")
    else:
        run(args)


if __name__ == "__main__":
    main()
