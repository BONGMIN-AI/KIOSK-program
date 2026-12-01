# 얼굴 검출기 SCRFD 전환

## 적용 범위

`face/scrfd.py`가 SCRFD-500MF의 얼굴 상자와 눈·코·입 5점을 기존 15개 숫자 배열로 변환한다. `face/opencv_face.py`의 얼굴 등록·로그인·스마일 미션과 `face/presence.py`의 접근 감지가 이 검출기를 사용한다. ArcFace 얼굴 특징 비교, MiniFASNet 사진 판정, D435 깊이 판정, 마스크·눈 가림 검사와 정면 요구는 유지한다. 모델 SHA-256은 `config.py`에서 확인한다.

## 바꾼 근거

2026-12-01 D435 동일 프레임 240장씩의 각도 실험에서 정확히 한 명 검출한 프레임은 오른쪽 회전 YuNet 115·SCRFD 240, 위 보기 YuNet 84·SCRFD 229였다. 왼쪽 회전은 210·240, 정면과 아래 보기는 양쪽 모두 240이었다. 이 결과는 현재 기준값 YuNet 0.9·SCRFD 0.5에서의 검출 비교이며 모델의 일반적인 정확도 우열을 뜻하지 않는다. 원본 로그와 발표 소스는 `C:/Users/kbm00/Desktop/AI프로젝트/발표PPT/검사용/logs/2026-12-01/`와 `C:/Users/kbm00/Desktop/AI프로젝트/발표PPT/얼굴검출_PPT소스_2026-12-01/`에 있다.

## 확인한 경로

- 동봉 SCRFD·ArcFace·MiniFASNet 파일의 SHA-256 검사 통과. 빠져 있던 ArcFace 모델은 기존 작업 환경의 지문이 일치하는 파일을 작업본에 복사했다.
- 저장된 정면 캡처에서 SCRFD 5점과 ArcFace 112×112 정렬을 확인했다. 같은 프레임의 YuNet/SCRFD 정렬 특징 코사인은 정면 두 장에서 0.970·0.973이었다. 이는 기존 등록 얼굴과의 실제 로그인 호환성을 보증하지 않는다.
- 저장된 마스크 캡처에서 SCRFD가 가까운 얼굴 1개를 찾고 기존 품질 검사가 마스크를 거부했다.
- 2026-12-01: 만료된 시연 행사로 실패하던 GUI 배너 검사를 수정했다. 행사·GUI 관련 테스트 40개가 통과했다. 전체 테스트는 이번 변경 뒤 다시 실행하지 않았다.

## 남은 현장 검증

실제 D435 앞에서 기존 등록 회원의 로그인, 새 얼굴 등록 후 로그인, 마스크·선글라스 안내, 스마일 미션, 대기 화면 접근 감지를 확인한다. 검출이 잘 되어도 정면·가림·실물·본인 확인 단계에서 거절될 수 있다. 기존 등록 얼굴의 특징은 지우거나 자동으로 다시 만들지 않았다. 인식이 불안정하면 비밀번호 로그인 후 얼굴을 다시 등록한다. 모델 가중치는 InsightFace의 비상업 연구용 조건을 따른다.

SCRFD 5점 복원은 [InsightFace 공식 구현](https://github.com/deepinsight/insightface/blob/master/python-package/insightface/model_zoo/scrfd.py)을 참고했다. 모델 가중치의 사용 조건은 [InsightFace 모델 안내](https://github.com/deepinsight/insightface/blob/master/python-package/docs/model_zoo.md)에 따른다.
