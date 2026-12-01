# YuNet과 SCRFD 얼굴 검출 비교

이 도구는 **얼굴을 찾는 단계만** 비교한다. ArcFace 본인 확인이나 MiniFASNet 사진 판별 결과를 뜻하지 않는다. 카메라 1대에서 받은 같은 컬러 프레임을 두 모델에 넣고 좌우 화면, 프레임별 CSV, 수동 캡처를 만든다.

## 준비

1. 프로젝트 Python 환경에 `opencv-python`, `numpy`, `onnxruntime`을 준비한다. D435를 쓸 때는 `pyrealsense2`도 필요하다. 기존 실행 환경을 사용할 수 있다.
2. YuNet은 `models/face_detection_yunet_2026may.onnx`를 기본으로 사용한다.
3. SCRFD 모델은 InsightFace 공식 `buffalo_sc` 묶음의 `det_500m.onnx`를 `models/scrfd_500m.onnx`로 준비했다. SHA-256은 `5e4447f50245bbd7966bd6c0fa52938c61474a04ec7def48753668a9d8b4ea3a`이다. 교육·비상업 연구용 모델 라이선스를 따른다. 다른 모델을 시험할 때만 `--scrfd-model`을 지정한다.

## 실행

프로그램 폴더에서 다음 예시를 실행한다. 모델 경로는 실제 위치로 바꾼다.

```powershell
& '.venv\Scripts\python.exe' tools\compare_face_detectors.py --camera d435 --condition light_on_near
```

USB 웹캠을 쓰면 `--camera usb --camera-index 0`으로 바꾼다. `q`는 종료, `c`는 현재 좌우 화면 PNG 저장, `0`·`1`·`2`는 화면에 실제 얼굴이 몇 명인지 수동 표시한다. 기록하지 않은 프레임의 정답은 `unknown`이다. CSV는 종료 때까지 계속 저장되고, 30프레임마다 디스크에 반영한다. 원본 영상은 자동 저장하지 않는다.

`data/face_comparison/실행시각/`에 `detections.csv`, `metadata.json`, 선택적으로 `frame_*.png`가 생긴다. CSV에는 프레임 번호, 조건, 두 검출기의 검출 수, 처리 시간, 상자 좌표, 점수, 화면 FPS가 들어간다. 두 모델의 **원시 점수 자체를 우열로 비교하지 말고** 수동 정답에 대한 미검출·추가 검출과 처리 시간을 비교한다.

여러 실행 결과를 발표용 표·그래프로 만들려면 다음과 같이 실행한다.

```powershell
& '.venv\Scripts\python.exe' tools\plot_face_comparison.py data\face_comparison\RUN1\detections.csv data\face_comparison\RUN2\detections.csv --output data\face_comparison\발표그래프
```

`summary.csv`와 PPT에 삽입할 수 있는 `latency_chart.svg`가 생성된다. 조명 전후는 참가자, 거리, 카메라 위치를 고정하고 조건명만 바꿔 반복한다. 캡처에는 얼굴이 보이므로 당사자 동의를 받고 발표에 쓸 파일만 선별한다.

## 준비 상태

코드와 로그·그래프 출력, 두 ONNX 모델의 빈 프레임 추론을 확인했다. 현재 PC에는 D435 장치가 연결되지 않았고 USB 카메라 0번도 열리지 않아 실물 얼굴 비교 결과는 아직 없다.

모델 참고: [InsightFace SCRFD 공식 구현](https://github.com/deepinsight/insightface/tree/master/detection/scrfd), [InsightFace 모델 안내](https://github.com/deepinsight/insightface/blob/master/python-package/docs/model_zoo.md)
