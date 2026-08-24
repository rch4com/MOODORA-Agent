# AI Music Factory 개발 상세 요구사항

- 문서 버전: v1.0
- 작성일: 2026-07-19
- 대상: 제품 기획자, 백엔드 개발자, 프론트엔드 개발자, AI·오디오 엔지니어, QA, 운영자
- 개발 방식 권장: TDD + 단계적 MVP
- 기본 기술 제안: ASP.NET Core 8, PostgreSQL 또는 SQLite, Python Audio Service, FFmpeg, 로컬 파일 시스템 또는 S3 호환 스토리지

---

## 1. 문서 목적

본 문서는 LLM과 Suno MCP를 기반으로 단발성 음악, 테마형 다곡 프로젝트, 보이스 캐릭터 기반 음악, 파생 버전 및 장시간 믹스를 제작·관리하기 위한 상세 기능 요구사항을 정의함.

기능 ID를 기준으로 개발, 테스트, 추적할 수 있도록 구성함.

---

## 2. 시스템 범위

### 2.1 포함 범위

- 사용자 및 프로젝트 관리
- 단발곡과 테마형 프로젝트 생성
- Theme Bible과 Track Blueprint 생성
- 가사, 스타일, 보이스 프롬프트 생성
- Suno MCP Capability 동적 조회
- Suno 생성 요청과 상태 추적
- 후보 음원 다운로드와 버전 관리
- Voice Character와 Voice Asset 관리
- 일반 음원에서 보이스 특징 추출
- 생성곡 보이스 일관성 평가
- WAV 변환과 음량 정규화
- FFmpeg 크로스페이드와 장시간 믹스
- 챕터 및 배포 메타데이터 생성
- 로그, 비용, 재시도, 감사 이력

### 2.2 제외 범위

- 완전 자동 유튜브 업로드
- 디지털 유통사 API 직접 등록
- 전문 DAW 전체 기능
- 실존 가수의 동의 없는 음성 복제
- 저작권 침해 목적의 음악 모방

---

## 3. 권장 아키텍처

```mermaid
flowchart TD
    UI[Web UI / CLI] --> API[ASP.NET Core API]
    API --> DB[(PostgreSQL / SQLite)]
    API --> Q[Job Queue]
    API --> FS[Asset Storage]

    Q --> PLANNER[LLM Planner Worker]
    Q --> SUNO[Suno MCP Worker]
    Q --> DOWNLOAD[Asset Download Worker]
    Q --> ANALYZER[Python Audio Analyzer]
    Q --> MIXER[FFmpeg Mix Worker]

    SUNO --> MCP[Suno MCP Provider]
    MCP --> WEBHOOK[Callback Endpoint]
    WEBHOOK --> API

    ANALYZER --> DB
    MIXER --> FS
```

### 3.1 컴포넌트

| 컴포넌트 | 역할 |
|---|---|
| Web UI | 프로젝트, Track, Voice, 후보, Mix 관리 |
| CLI | 자동화와 로컬 운영 |
| API | 도메인 로직과 외부 인터페이스 |
| LLM Planner | Theme Bible, Track Plan, 가사, Prompt 생성 |
| Suno Worker | MCP 호출과 재시도 |
| Capability Registry | 모델과 Action 지원 범위 관리 |
| Download Worker | MP3, WAV, STEM, JSON 다운로드 |
| Audio Analyzer | BPM, LUFS, Pitch, Timbre, Voice 분석 |
| Mix Worker | FFmpeg 정규화, 크로스페이드, 인코딩 |
| Storage | 원본 및 파생 자산 보관 |
| Database | 메타데이터와 작업 상태 저장 |

---

## 4. 도메인 모델

### 4.1 Project

| 필드 | 형식 | 필수 | 설명 |
|---|---|---:|---|
| project_id | UUID/String | Y | 프로젝트 ID |
| code | String | Y | 사람이 읽는 코드 |
| name | String | Y | 프로젝트명 |
| creation_mode | Enum | Y | 제작 모드 |
| theme | Text | Y | 주제 |
| status | Enum | Y | 프로젝트 상태 |
| blueprint_type | Enum | N | 테마형 Blueprint |
| target_track_count | Integer | N | 목표 곡 수 |
| target_duration_sec | Integer | N | 목표 길이 |
| default_voice_character_id | String | N | 기본 보이스 |
| created_at | DateTime | Y | 생성 시각 |
| updated_at | DateTime | Y | 수정 시각 |
| approved_at | DateTime | N | 최종 승인 시각 |

### 4.2 ThemeBible

| 필드 | 설명 |
|---|---|
| theme_bible_id | ID |
| project_id | 프로젝트 |
| version | 버전 |
| genres | 공통 장르 |
| moods | 공통 분위기 |
| sound_palette | 공통 악기와 음향 |
| visual_palette | 이미지·영상 색감 |
| shared_motifs | 공통 상징 |
| excluded_elements | 제외 요소 |
| bpm_min / bpm_max | BPM 범위 |
| vocal_ratio | 보컬 비중 |
| language_policy | 언어 정책 |
| narrative_summary | 전체 서사 |
| llm_request_json | LLM 요청 |
| llm_response_json | LLM 원본 응답 |
| approved | 승인 여부 |

### 4.3 TrackPlan

| 필드 | 설명 |
|---|---|
| track_plan_id | ID |
| project_id | 프로젝트 |
| track_no | 순서 |
| title | 제목 |
| role | 곡의 역할 |
| synopsis | 곡의 장면·사건 |
| target_bpm | 목표 BPM |
| target_duration_sec | 목표 길이 |
| energy | 0~100 |
| vocal_mode | NONE, LEAD, DUET, WORDLESS |
| voice_character_id | 보이스 캐릭터 |
| instruments | 악기 |
| structure | 곡 구조 |
| intro_spec | 인트로 |
| outro_spec | 아웃트로 |
| mood_tags | 감정 |
| lyric_perspective | 가사 관점 |
| lyric_keywords | 핵심 단어 |
| negative_style | 제외 요소 |
| generation_recipe | Recipe |
| status | 상태 |
| version | 버전 |

### 4.4 GenerationRecipe

| 필드 | 설명 |
|---|---|
| recipe_id | ID |
| type | QUICK, CUSTOM, PERSONA, VOX, COVER, INSPO 등 |
| action_name | MCP Action |
| model | 모델 |
| instrumental | 인스트루멘털 여부 |
| weirdness | 실험성 |
| style_influence | 스타일 영향도 |
| audio_weight | 참조 음원 영향도 |
| variation_category | 변형 강도 |
| candidate_count | 후보 수 |
| fallback_recipe_ids | 실패 대안 |
| input_mapping_json | Action 매개변수 매핑 |
| capability_requirements | 필요한 기능 |

### 4.5 GenerationJob

| 필드 | 설명 |
|---|---|
| generation_job_id | ID |
| project_id | 프로젝트 |
| track_plan_id | Track |
| recipe_id | Recipe |
| provider | MCP 제공자 |
| provider_task_id | 외부 Task ID |
| action_name | 호출 Action |
| model | 사용 모델 |
| prompt | 최종 프롬프트 |
| lyrics | 가사 |
| style | 스타일 |
| negative_style | 제외 스타일 |
| request_json | 원본 요청 |
| response_json | 원본 응답 |
| callback_received | Callback 수신 여부 |
| status | 작업 상태 |
| retry_count | 재시도 수 |
| cost_estimate | 예상·실제 비용 |
| started_at | 시작 |
| completed_at | 완료 |
| error_code | 오류 코드 |
| error_message | 오류 메시지 |

### 4.6 AudioCandidate

| 필드 | 설명 |
|---|---|
| candidate_id | ID |
| generation_job_id | 생성 작업 |
| provider_audio_id | 외부 음원 ID |
| candidate_no | 후보 번호 |
| title | 제목 |
| source_url | 생성 URL |
| duration_sec | 길이 |
| status | 상태 |
| selected | 선택 여부 |
| quality_score | 품질 점수 |
| voice_score | 보이스 점수 |
| theme_score | 세계관 점수 |
| duplicate_score | 중복도 |
| created_at | 생성 시각 |

### 4.7 AudioAsset

| 필드 | 설명 |
|---|---|
| asset_id | ID |
| project_id | 프로젝트 |
| track_plan_id | Track |
| candidate_id | 후보 |
| asset_type | MP3, WAV, STEM, VOCALS, MIDI, MIX 등 |
| role | SOURCE, SELECTED, NORMALIZED, MASTER |
| path | 로컬 또는 Object Storage 경로 |
| mime_type | MIME |
| size_bytes | 크기 |
| sha256 | 해시 |
| sample_rate | 샘플레이트 |
| channels | 채널 |
| bit_depth | 비트 깊이 |
| codec | 코덱 |
| created_at | 생성 시각 |
| immutable | 원본 불변 여부 |

### 4.8 VoiceCharacter

| 필드 | 설명 |
|---|---|
| voice_character_id | ID |
| name | 이름 |
| version | 버전 |
| identity_type | ORIGINAL, LICENSED, PROVIDER_PERSONA |
| gender_presentation | 성별 표현 |
| age_impression | 연령 인상 |
| register | 음역 |
| pitch_level | 음높이 |
| languages | 언어 |
| accent | 억양 |
| warmth | 따뜻함 0~1 |
| brightness | 밝기 0~1 |
| darkness | 어두움 0~1 |
| huskiness | 허스키 0~1 |
| breathiness | 호흡감 0~1 |
| nasality | 비음 0~1 |
| roughness | 거칠기 0~1 |
| vibrato_amount | 비브라토 0~1 |
| articulation | 발음 선명도 0~1 |
| provider_persona_id | Persona ID |
| provider_voice_id | Voice ID |
| prompt_positive | 긍정 프롬프트 |
| prompt_negative | 제외 프롬프트 |
| status | 상태 |

### 4.9 VoiceAsset

| 필드 | 설명 |
|---|---|
| voice_asset_id | ID |
| voice_character_id | 캐릭터 |
| asset_id | 보컬 파일 |
| ownership_type | SELF, LICENSED, GENERATED |
| consent_reference | 동의 근거 |
| usage_scope | 사용 범위 |
| valid_from / valid_to | 유효 기간 |
| quality_score | 품질 |
| is_primary | 대표 자산 |
| deleted_at | 삭제 시각 |

### 4.10 VoiceFingerprint

| 필드 | 설명 |
|---|---|
| fingerprint_id | ID |
| voice_character_id | 캐릭터 |
| source_asset_id | 분석 원본 |
| f0_median_hz | 중앙 F0 |
| f0_p10_hz | 하위 F0 |
| f0_p90_hz | 상위 F0 |
| range_semitones | 음역 |
| spectral_centroid | 음색 밝기 |
| hnr_db | HNR |
| cpp_db | CPP |
| vibrato_rate_hz | 비브라토 속도 |
| vibrato_depth_cents | 비브라토 깊이 |
| speaker_embedding | 벡터 또는 외부 저장 참조 |
| separation_score | 보컬 분리 품질 |
| confidence | 신뢰도 |
| analyzer_version | 분석기 버전 |
| analyzed_at | 분석 시각 |

### 4.11 MixSession

| 필드 | 설명 |
|---|---|
| mix_session_id | ID |
| project_id | 프로젝트 |
| version | 버전 |
| target_lufs | 목표 LUFS |
| true_peak | 목표 피크 |
| sample_rate | 샘플레이트 |
| bit_depth | 비트 깊이 |
| default_crossfade_sec | 기본 전환 |
| track_order_json | 곡 순서 |
| filter_graph | FFmpeg Filter |
| status | 상태 |
| result_asset_id | 결과 |
| chapter_asset_id | 챕터 |
| log_asset_id | FFmpeg 로그 |

---

## 5. 상태 모델

### 5.1 Project 상태

```text
DRAFT
→ PLANNING
→ PLAN_REVIEW
→ GENERATING
→ CANDIDATE_REVIEW
→ MIX_PREPARATION
→ MIXING
→ FINAL_REVIEW
→ APPROVED
→ RELEASED
→ ARCHIVED
```

### 5.2 Track 상태

```text
PLANNED
→ PROMPT_READY
→ QUEUED
→ GENERATING
→ GENERATED
→ DOWNLOADING
→ ANALYZING
→ REVIEW_REQUIRED
→ SELECTED
→ MIX_READY
→ MIXED
```

예외 상태:

```text
GENERATION_FAILED
DOWNLOAD_FAILED
ANALYSIS_FAILED
QC_REJECTED
RIGHTS_HOLD
CANCELLED
```

### 5.3 GenerationJob 상태

```text
CREATED
→ SUBMITTED
→ PROCESSING
→ SUCCEEDED
→ RESULT_PARSED
```

실패:

```text
RETRY_PENDING
FAILED
TIMED_OUT
CANCELLED
```

### 5.4 MixSession 상태

```text
DRAFT
→ VALIDATING
→ NORMALIZING
→ BUILDING_FILTER
→ MIXING
→ ENCODING
→ VERIFYING
→ COMPLETED
```

---

## 6. 기능 요구사항

# 6.1 프로젝트 관리

### FR-PROJ-001 프로젝트 생성

사용자는 제작 모드를 선택하고 프로젝트를 생성할 수 있어야 함.

필수 입력:

- 프로젝트명
- 제작 모드
- 주제
- 목표 곡 수 또는 단발곡
- 목표 길이
- 기본 언어

인수 기준:

- 생성 시 고유 `project_id`와 프로젝트 코드가 발급됨
- 기본 상태는 `DRAFT`임
- 생성 이벤트가 감사 로그에 기록됨

### FR-PROJ-002 제작 모드

다음 모드를 지원해야 함.

- QUICK_SINGLE
- DIRECTED_SINGLE
- THEME_COLLECTION
- CHARACTER_RELEASE
- VARIATION_PACK
- INSTRUMENTAL_FIRST
- VOCAL_FIRST
- REFERENCE_INSPIRED
- LONG_FORM

### FR-PROJ-003 프로젝트 복제

기존 프로젝트의 Theme Bible, TrackPlan, Voice 설정을 복제하여 새 프로젝트를 생성할 수 있어야 함.

### FR-PROJ-004 프로젝트 버전

Theme Bible과 TrackPlan 변경 시 버전을 증가시키고 과거 버전을 조회할 수 있어야 함.

---

# 6.2 Theme Bible 및 Track Blueprint

### FR-PLAN-001 Theme Bible 생성

LLM은 주제를 다음 구조로 확장해야 함.

- 장르
- 분위기
- 주요 악기
- 음향 질감
- 공통 상징
- 시각적 색감
- BPM 범위
- 보컬 비중
- 공통 Voice Character
- 제외 요소
- 전체 서사

### FR-PLAN-002 Blueprint 선택

사용자는 Blueprint를 직접 선택하거나 LLM 추천을 받을 수 있어야 함.

지원 유형:

- NARRATIVE_ARC
- ENERGY_WAVE
- TIME_JOURNEY
- LOCATION_JOURNEY
- MOOD_MATRIX
- GENRE_EXPLORATION
- CHARACTER_CAST
- FUNCTIONAL_MIX
- CUSTOM

### FR-PLAN-003 Track 역할 분배

테마형 프로젝트에서 LLM은 목표 곡 수만큼 서로 다른 Track 역할을 생성해야 함.

인수 기준:

- Track 번호가 중복되지 않음
- 모든 Track에 역할, 감정, 에너지, 보컬 유무가 존재함
- 동일 프롬프트의 단순 복제는 허용하지 않음
- 인접 Track의 에너지 차이가 설정된 최대값을 넘으면 경고함

### FR-PLAN-004 곡별 차별성 검증

다음 항목 중 최소 3개 이상이 다른 Track과 달라야 함.

- BPM
- 보컬 모드
- 핵심 악기
- 에너지
- 곡 구조
- 감정
- 인트로
- 아웃트로
- 가사 관점

### FR-PLAN-005 계획 승인

사용자는 Theme Bible과 전체 TrackPlan을 승인하거나 개별 Track을 수정할 수 있어야 함.

---

# 6.3 LLM Prompt 및 가사

### FR-LLM-001 Prompt Compiler

시스템은 다음 입력을 결합해 최종 Suno 프롬프트를 생성해야 함.

```text
공통 Theme Bible
+ Track 역할
+ 곡별 음악 사양
+ Voice Character
+ 장르별 보정
+ 인트로·아웃트로
+ 제외 요소
```

### FR-LLM-002 Prompt 길이 관리

Provider 제한에 맞게 Prompt를 요약해야 하며, 제거된 정보는 로그에 기록해야 함.

### FR-LLM-003 가사 생성

보컬 Track은 다음 정보를 기반으로 가사를 생성해야 함.

- 언어
- 곡 역할
- 곡 구조
- 화자 관점
- 핵심 단어
- 금지 단어
- 이전 Track 가사 요약

### FR-LLM-004 가사 중복 방지

같은 프로젝트 내 Track 간 다음 항목을 검사해야 함.

- 제목 중복
- 후렴 핵심 문장 중복
- 상징 과다 반복
- 동일한 서사 사건 반복

### FR-LLM-005 구조 태그

Provider가 지원하는 경우 Verse, Chorus, Bridge, Outro 등의 구조 태그를 포함해야 함.

### FR-LLM-006 결과 원본 보관

LLM Request와 Response 원문을 JSON으로 보관해야 함.

---

# 6.4 Suno MCP Capability Registry

### FR-CAP-001 기능 조회

애플리케이션 시작 또는 관리자의 갱신 요청 시 모델과 Action 목록을 조회해야 함.

### FR-CAP-002 Capability 저장

다음 정보를 저장해야 함.

- Provider
- Action
- 모델
- 지원 매개변수
- 최대 길이
- 지원 형식
- Callback 지원
- Persona 지원
- Voice 지원
- 최근 확인 시각

### FR-CAP-003 하드코딩 방지

GenerationRecipe 실행 전 필요한 Capability를 검증해야 함.

### FR-CAP-004 Fallback

필요 기능이 없으면 다음 중 하나를 수행함.

- 대체 Recipe 사용
- Prompt 기반 생성으로 전환
- 사용자에게 기능 미지원 표시
- 작업 보류

### FR-CAP-005 관리자 재조회

관리자는 Capability를 즉시 갱신할 수 있어야 함.

---

# 6.5 Suno 생성

### FR-GEN-001 기본 음악 생성

Quick Single 또는 간단한 인스트루멘털 생성에 기본 생성 Action을 사용할 수 있어야 함.

### FR-GEN-002 Custom Music 생성

다음 정보를 가능한 범위에서 전달해야 함.

- 제목
- 가사
- 스타일
- 제외 스타일
- 인스트루멘털
- 보이스 성향
- 실험성
- 스타일 영향도
- 변형 강도
- 모델
- Callback URL

### FR-GEN-003 Persona 생성

선택된 AudioCandidate 또는 VoiceAsset으로 Persona를 생성할 수 있어야 함.

### FR-GEN-004 Persona 기반 생성

Voice Character의 Persona ID를 사용해 새 곡을 생성할 수 있어야 함.

### FR-GEN-005 Persona VOX

Provider가 지원하면 보이스 일관성이 중요한 Track에 VOX Recipe를 적용할 수 있어야 함.

### FR-GEN-006 곡 연장

사용자는 선택한 곡의 지정 위치부터 Extend할 수 있어야 함.

### FR-GEN-007 Concat

Extend로 생성된 연속 세그먼트를 하나의 곡으로 결합할 수 있어야 함.

### FR-GEN-008 Replace Section

곡의 시작·종료 구간을 지정하여 해당 구간만 재생성할 수 있어야 함.

### FR-GEN-009 Cover

선택한 곡을 다른 장르 또는 편곡으로 변환할 수 있어야 함.

### FR-GEN-010 Remaster

선택한 곡을 리마스터할 수 있어야 함.

### FR-GEN-011 Upload 기반 작업

외부 음원을 업로드하고 지원되는 경우 Extend, Cover, Underpainting, Overpainting을 실행할 수 있어야 함.

### FR-GEN-012 Inspo

1~4개 참조 음원을 사용해 새 곡을 생성할 수 있어야 함.

### FR-GEN-013 Batch Orchestration

테마형 프로젝트에서 여러 Track을 Queue로 등록해야 함.

기본 정책:

- 동시 실행 수: 설정 가능
- 기본값: 3
- 최대값: Provider 제한 이하
- 곡당 후보 수: 기본 2개

### FR-GEN-014 Callback

Provider가 Callback을 지원하면 완료 이벤트를 수신해야 함.

### FR-GEN-015 Polling Fallback

Callback이 일정 시간 내 수신되지 않으면 Task 상태를 Polling해야 함.

### FR-GEN-016 완료 검증

URL 존재만으로 성공 처리하지 않고 완료 상태와 Success 값을 검증해야 함.

### FR-GEN-017 재시도

- 네트워크 오류
- Rate Limit
- 일시적 Provider 오류
- Callback 누락

에 대해 재시도해야 함.

### FR-GEN-018 멱등성

동일 GenerationJob이 중복 실행되어도 같은 외부 Task를 재사용하거나 중복 결과를 감지해야 함.

---

# 6.6 자산 다운로드

### FR-ASSET-001 즉시 다운로드

생성 완료 후 MP3 또는 WAV를 즉시 로컬 또는 Object Storage에 다운로드해야 함.

### FR-ASSET-002 원본 URL만 저장 금지

외부 URL만으로 자산을 완료 처리하면 안 됨.

### FR-ASSET-003 WAV 요청

선택된 후보는 Provider가 지원할 경우 WAV를 추가 요청할 수 있어야 함.

### FR-ASSET-004 STEM 요청

다음을 요청할 수 있어야 함.

- 2 Stem
- All Stems
- Vocal Extraction
- MIDI
- Timing
- MP4 Preview

### FR-ASSET-005 해시

다운로드 완료 후 SHA-256을 계산해야 함.

### FR-ASSET-006 불변 원본

SOURCE 역할의 원본 파일은 수정하지 않아야 함.

### FR-ASSET-007 파일명 규칙

권장 규칙:

```text
{ProjectCode}-{TrackNo:00}-{CandidateNo}-{AssetType}-{Version}
```

### FR-ASSET-008 폴더 구조

권장 구조:

```text
/projects/{project-code}/
  brief/
  prompts/
  lyrics/
  source/
  selected/
  stems/
  normalized/
  mix/
  artwork/
  logs/
```

---

# 6.7 Voice Character

### FR-VOICE-001 캐릭터 생성

사용자는 Voice Character를 생성하고 다음 속성을 입력할 수 있어야 함.

- 성별 표현
- 연령 인상
- 음역
- 음높이
- 언어
- 억양
- 따뜻함
- 밝기
- 어두움
- 허스키함
- 호흡감
- 비음
- 거칠기
- 비브라토
- 발음
- 감정 표현

### FR-VOICE-002 수치 범위

연속형 특성은 0~1 범위로 저장해야 함.

### FR-VOICE-003 Prompt 생성

Voice Character를 긍정·제외 프롬프트로 변환할 수 있어야 함.

### FR-VOICE-004 장르별 Voice Variant

동일 Voice Character에 장르별 가변 속성을 적용할 수 있어야 함.

예:

- 시티팝
- 재즈
- 록
- 앰비언트
- 수면 음악

### FR-VOICE-005 Persona 연결

Voice Character에 Provider Persona ID 또는 Voice ID를 연결할 수 있어야 함.

### FR-VOICE-006 Voice Asset 동의

실제 음성 파일에는 소유권, 사용 범위, 동의 근거, 유효 기간을 입력해야 함.

### FR-VOICE-007 캐릭터 버전

핵심 음색이 변경되면 버전을 증가시켜야 함.

---

# 6.8 보이스 특징 추출

### FR-VAN-001 입력 형식

MP3, WAV 등 일반 음원을 입력할 수 있어야 함.

### FR-VAN-002 표준화

FFmpeg로 분석용 형식을 생성해야 함.

- 48 kHz Stereo WAV
- 필요 시 16 kHz Mono PCM

### FR-VAN-003 보컬 분리

보컬과 반주를 분리해야 함.

### FR-VAN-004 분석 품질

다음을 계산해야 함.

- Vocal Separation Score
- Lead Vocal Purity
- Reverb Level
- Backing Vocal Probability
- Multiple Singer Probability
- Overall Confidence

### FR-VAN-005 Pitch

다음을 분석해야 함.

- F0 Median
- F0 P10
- F0 P90
- Range Semitones
- Pitch Confidence

### FR-VAN-006 Timbre

다음을 분석해야 함.

- Spectral Centroid
- Spectral Rolloff
- MFCC
- Spectral Contrast
- Formant 관련 값

### FR-VAN-007 Huskiness

다음을 조합하여 허스키 점수와 신뢰도를 계산해야 함.

- HNR
- CPP
- Spectral Tilt
- 고주파 노이즈 비율
- 주기성
- 분리 품질

### FR-VAN-008 Breathiness

호흡감 점수와 신뢰도를 계산해야 함.

### FR-VAN-009 Vibrato

다음을 계산해야 함.

- Rate Hz
- Depth Cents
- Usage Ratio
- 시작 지연

### FR-VAN-010 Speaker Embedding

동일 캐릭터 비교를 위한 임베딩을 생성할 수 있어야 함.

### FR-VAN-011 자동 캐릭터 초안

분석값을 사람이 읽을 수 있는 Voice Character 초안으로 변환해야 함.

### FR-VAN-012 사람 승인

Confidence가 기준 미만인 분석은 자동 반영하지 않아야 함.

기본 기준:

```text
overall_confidence < 0.75
→ REVIEW_REQUIRED
```

### FR-VAN-013 성별 자동 확정 금지

Pitch만으로 성별이나 성 정체성을 자동 확정하지 않아야 함.

---

# 6.9 생성곡 Voice Consistency

### FR-VQC-001 재분석

Persona 또는 Voice Character를 사용한 생성곡의 보컬을 다시 분석해야 함.

### FR-VQC-002 기준 비교

기준 VoiceFingerprint와 생성곡을 비교해야 함.

### FR-VQC-003 점수

기본 예시:

```text
Speaker Embedding        35%
Pitch Range              20%
Timbre                   20%
Huskiness/Breathiness    10%
Vibrato                  10%
Human Review              5%
```

### FR-VQC-004 판정

```text
85 이상 → 자동 승인 후보
70~84   → 사람 검토
70 미만 → 재생성 또는 제외
```

임계값은 프로젝트 설정으로 변경할 수 있어야 함.

### FR-VQC-005 자동 재생성

점수 미달 시 설정에 따라 Persona VOX 또는 Prompt 보강 Recipe로 재생성할 수 있어야 함.

---

# 6.10 자동 품질 분석

### FR-QC-001 오디오 메타데이터

FFprobe로 다음 값을 추출해야 함.

- 길이
- 코덱
- 샘플레이트
- 채널
- 비트레이트
- 비트 깊이

### FR-QC-002 음량

다음을 분석해야 함.

- Integrated LUFS
- Loudness Range
- True Peak
- RMS

### FR-QC-003 이상 감지

다음을 감지해야 함.

- 과도한 무음
- 클리핑
- 갑작스러운 종료
- 지나치게 짧은 곡
- 손상 파일
- 비정상적인 채널
- 긴 무보컬 구간
- 심한 노이즈

### FR-QC-004 BPM과 조성

BPM과 Key를 분석하고 TrackPlan 목표와 비교해야 함.

### FR-QC-005 Theme Score

TrackPlan과 실제 결과의 장르·감정 일치도를 평가해야 함.

### FR-QC-006 중복 감지

동일 프로젝트 내 음향적 중복 또는 매우 유사한 후보를 감지해야 함.

---

# 6.11 후보 검토

### FR-REV-001 후보 플레이어

사용자는 Track별 후보를 연속 재생하고 비교할 수 있어야 함.

### FR-REV-002 평가

다음 항목을 점수화할 수 있어야 함.

- 멜로디
- 보컬 자연스러움
- 가사
- 세계관
- 음질
- 트랙 역할
- 재청취 의향

### FR-REV-003 선택

Track당 하나 이상의 후보를 Selected로 지정할 수 있어야 함.

### FR-REV-004 교체 작업

검토 화면에서 다음 작업을 요청할 수 있어야 함.

- Regenerate
- Replace Section
- Extend
- Cover
- Remaster
- Reject

### FR-REV-005 승인 이력

누가 언제 어떤 후보를 승인했는지 기록해야 함.

---

# 6.12 FFmpeg 정규화

### FR-MIX-001 입력 검증

선택된 모든 파일이 존재하고 읽을 수 있는지 확인해야 함.

### FR-MIX-002 중간 포맷

기본 내부 포맷:

- WAV
- 48 kHz
- Stereo
- 24-bit PCM

### FR-MIX-003 Loudnorm 2-pass

가능하면 FFmpeg `loudnorm` 2-pass를 사용해야 함.

### FR-MIX-004 목표값

프로젝트별로 다음 값을 설정할 수 있어야 함.

- Target LUFS
- LRA
- True Peak

### FR-MIX-005 원본 유지

정규화 파일은 별도 파생 자산으로 생성해야 함.

---

# 6.13 FFmpeg 믹스

### FR-MIX-006 곡 순서

사용자는 LLM 추천 순서 또는 수동 순서를 사용할 수 있어야 함.

### FR-MIX-007 전환 점수

LLM 또는 분석기가 다음을 기준으로 인접 후보를 추천할 수 있어야 함.

- BPM 차이
- 조성 호환성
- 에너지 차이
- 분위기
- 인트로·아웃트로 유형

### FR-MIX-008 크로스페이드

기본값과 Track별 Override를 지원해야 함.

### FR-MIX-009 Acrossfade Filter

FFmpeg Filter Graph를 자동 생성해야 함.

### FR-MIX-010 긴 명령 처리

Track 수가 많을 경우 다음 중 하나를 지원해야 함.

- 단일 Filter Graph
- 중간 WAV 순차 생성
- 구간별 Mix 후 최종 Concat

반복 인코딩 손실을 피하기 위해 중간 파일은 PCM WAV를 사용해야 함.

### FR-MIX-011 Fade

첫 곡 Fade-in과 마지막 곡 Fade-out을 설정할 수 있어야 함.

### FR-MIX-012 최종 리미팅

완성 Mix에 최종 Loudness 검증과 필요 시 Limiting을 수행해야 함.

### FR-MIX-013 출력

다음을 생성할 수 있어야 함.

- Master WAV
- Distribution WAV
- MP3
- AAC
- Preview MP3

### FR-MIX-014 로그

실행한 전체 FFmpeg Command와 STDOUT/STDERR를 저장해야 함.

### FR-MIX-015 재현성

동일 MixSession 설정으로 동일 결과를 다시 생성할 수 있어야 함.

---

# 6.14 챕터 및 메타데이터

### FR-META-001 챕터 계산

Track 시작 시각을 크로스페이드 길이를 반영해 계산해야 함.

### FR-META-002 챕터 출력

다음 형식으로 출력해야 함.

```text
00:00 Track 01
03:42 Track 02
07:31 Track 03
```

### FR-META-003 제목 생성

LLM은 프로젝트, 계절, 목적, 길이를 기반으로 YouTube 제목 후보를 생성해야 함.

### FR-META-004 설명문 생성

다음을 포함한 설명문을 생성해야 함.

- 프로젝트 콘셉트
- Track List
- Chapter
- Voice Character
- 제작 방식
- 권리 표기
- 해시태그

### FR-META-005 배포 메타데이터

개별 음원에 다음 항목을 관리해야 함.

- Track Title
- Artist
- Album
- Language
- Genre
- Explicit
- Writer
- Composer
- Release Date
- ISRC
- UPC
- Cover Asset

---

# 6.15 권리 및 감사 로그

### FR-RGT-001 생성 증빙

다음을 기록해야 함.

- 생성 시각
- 사용 모델
- Provider
- 구독·계정 참조
- Prompt
- 가사
- 원본 Request/Response
- 생성 파일 해시

### FR-RGT-002 사람 기여

다음을 기록할 수 있어야 함.

- 주제 기획
- 가사 작성
- 가사 수정
- 후보 선택
- Track 순서
- 믹싱
- 최종 승인

### FR-RGT-003 음성 권리

VoiceAsset은 사용 동의와 만료 정책이 없으면 ACTIVE로 전환할 수 없어야 함.

### FR-RGT-004 삭제

동의 철회 시 관련 VoiceAsset을 사용 중지하고 향후 생성에서 제외해야 함.

### FR-RGT-005 감사 로그

생성, 수정, 승인, 삭제, 재처리 이벤트를 기록해야 함.

---

## 7. API 요구사항

아래는 예시 REST API이며 실제 구현 시 버전을 포함함.

### 7.1 Project

```http
POST   /api/v1/projects
GET    /api/v1/projects
GET    /api/v1/projects/{projectId}
PATCH  /api/v1/projects/{projectId}
POST   /api/v1/projects/{projectId}/clone
POST   /api/v1/projects/{projectId}/approve
```

### 7.2 Planning

```http
POST   /api/v1/projects/{projectId}/theme-bible/generate
POST   /api/v1/projects/{projectId}/track-plans/generate
GET    /api/v1/projects/{projectId}/track-plans
PATCH  /api/v1/track-plans/{trackPlanId}
POST   /api/v1/projects/{projectId}/plan/approve
```

### 7.3 Generation

```http
POST   /api/v1/track-plans/{trackPlanId}/generate
POST   /api/v1/projects/{projectId}/generate-batch
GET    /api/v1/generation-jobs/{jobId}
POST   /api/v1/generation-jobs/{jobId}/retry
POST   /api/v1/generation-jobs/{jobId}/cancel
POST   /api/v1/providers/suno/callback
```

### 7.4 Candidate

```http
GET    /api/v1/track-plans/{trackPlanId}/candidates
POST   /api/v1/candidates/{candidateId}/select
POST   /api/v1/candidates/{candidateId}/reject
POST   /api/v1/candidates/{candidateId}/remaster
POST   /api/v1/candidates/{candidateId}/cover
POST   /api/v1/candidates/{candidateId}/extend
POST   /api/v1/candidates/{candidateId}/replace-section
```

### 7.5 Voice

```http
POST   /api/v1/voice-characters
GET    /api/v1/voice-characters
GET    /api/v1/voice-characters/{voiceCharacterId}
PATCH  /api/v1/voice-characters/{voiceCharacterId}
POST   /api/v1/voice-characters/{voiceCharacterId}/assets
POST   /api/v1/voice-characters/{voiceCharacterId}/create-persona
POST   /api/v1/voice-analysis
GET    /api/v1/voice-analysis/{analysisId}
```

### 7.6 Mix

```http
POST   /api/v1/projects/{projectId}/mix-sessions
PATCH  /api/v1/mix-sessions/{mixSessionId}
POST   /api/v1/mix-sessions/{mixSessionId}/validate
POST   /api/v1/mix-sessions/{mixSessionId}/render
GET    /api/v1/mix-sessions/{mixSessionId}
GET    /api/v1/mix-sessions/{mixSessionId}/chapters
```

### 7.7 Capability

```http
GET    /api/v1/providers/suno/capabilities
POST   /api/v1/providers/suno/capabilities/refresh
```

---

## 8. CLI 요구사항

```powershell
musicfactory project create `
  --mode THEME_COLLECTION `
  --theme "비 오는 서울 새벽 드라이브" `
  --tracks 12 `
  --duration 60

musicfactory plan generate --project PRJ-2026-001

musicfactory generate batch `
  --project PRJ-2026-001 `
  --parallel 3 `
  --candidates 2

musicfactory analyze --project PRJ-2026-001

musicfactory mix render `
  --project PRJ-2026-001 `
  --lufs -14 `
  --crossfade 8
```

CLI는 JSON 출력 옵션을 지원해야 함.

---

## 9. 비기능 요구사항

### NFR-001 보안

- API Key와 Provider Token은 Secret Store 또는 환경 변수로 관리함
- 로그에 Token을 기록하지 않음
- VoiceAsset 접근 권한을 제한함
- Callback 요청을 서명 또는 Secret으로 검증함

### NFR-002 신뢰성

- 모든 Worker는 재시작 후 작업을 복구해야 함
- 작업은 멱등성을 보장해야 함
- 파일 다운로드는 임시 파일 후 원자적 Rename을 사용함

### NFR-003 성능

- 12곡 프로젝트의 상태 조회는 Batch API를 우선 사용함
- UI는 5초 이내에 현재 상태를 표시해야 함
- 오디오 분석은 비동기 처리함
- 동시 생성 수는 Provider 제한에 맞춰 설정함

### NFR-004 확장성

- Suno 외 Provider를 추가할 수 있는 Adapter 구조여야 함
- Storage는 Local과 S3 호환 구현을 교체할 수 있어야 함
- LLM Provider도 교체 가능해야 함

### NFR-005 관측성

다음을 제공해야 함.

- 구조화 로그
- Correlation ID
- Job ID
- Provider Task ID
- 처리 시간
- 오류율
- 비용
- Queue 길이
- 저장 용량

### NFR-006 데이터 보존

- 원본 Prompt와 Response는 삭제 정책 전까지 보존함
- SOURCE AudioAsset은 불변으로 관리함
- 파생 자산은 재생성 가능 여부를 표시함

### NFR-007 호환성

- Windows 로컬 환경에서 FFmpeg 실행을 지원함
- 경로에 공백과 한글이 있어도 동작해야 함
- 긴 경로를 처리해야 함
- PowerShell과 CLI 모두 UTF-8을 사용함

### NFR-008 테스트 가능성

- Provider 호출은 인터페이스로 추상화함
- FFmpeg 실행은 Process Runner로 추상화함
- LLM 응답은 Fixture로 고정할 수 있어야 함
- 시간과 파일 시스템을 Mock할 수 있어야 함

---

## 10. 오류 코드

| 코드 | 설명 |
|---|---|
| CAPABILITY_NOT_SUPPORTED | Provider 기능 미지원 |
| MODEL_NOT_AVAILABLE | 모델 미지원 |
| PROVIDER_RATE_LIMIT | 호출 제한 |
| PROVIDER_AUTH_FAILED | 인증 실패 |
| GENERATION_TIMEOUT | 생성 시간 초과 |
| CALLBACK_INVALID | Callback 검증 실패 |
| RESULT_INCOMPLETE | 완료 결과 불완전 |
| DOWNLOAD_FAILED | 다운로드 실패 |
| HASH_MISMATCH | 파일 해시 이상 |
| AUDIO_CORRUPTED | 파일 손상 |
| VOICE_RIGHTS_REQUIRED | 음성 권리 정보 필요 |
| VOICE_ANALYSIS_LOW_CONFIDENCE | 분석 신뢰도 부족 |
| MIX_INPUT_MISSING | Mix 입력 파일 없음 |
| FFMPEG_FAILED | FFmpeg 오류 |
| LOUDNESS_VALIDATION_FAILED | 목표 음량 실패 |
| DUPLICATE_JOB | 중복 작업 |

---

## 11. TDD 테스트 요구사항

### 11.1 Unit Test

#### Project

- Project 생성 시 기본 상태가 DRAFT인지 검증함
- THEME_COLLECTION에서 track_count가 2 미만이면 실패함
- 단발곡 모드에서 불필요한 track_count를 정리함

#### TrackPlan

- Track 번호 중복을 차단함
- 에너지가 0~100 범위를 벗어나면 실패함
- 보컬 Track에 Voice가 없어도 생성 가능하지만 경고함
- 곡 차별성 규칙을 검증함

#### Prompt Compiler

- 공통 세계관과 곡별 속성을 결합함
- 길이 제한 초과 시 우선순위에 따라 축약함
- 금지 스타일을 분리함
- Voice Character의 고정 속성을 보존함

#### Capability Registry

- 필요한 Action이 없으면 Fallback을 선택함
- Cache 만료 시 재조회함
- Provider 응답 스키마 변화에 안전하게 실패함

#### Generation

- 동일 Idempotency Key의 중복 제출을 막음
- Callback과 Polling 결과가 중복 반영되지 않음
- Retry 한도를 초과하면 FAILED가 됨

#### Voice

- 실제 VoiceAsset은 권리 정보 없이는 활성화되지 않음
- 0~1 범위 외 값이 거절됨
- 성별은 Pitch 분석으로 자동 수정되지 않음

#### Mix

- Track N개의 크로스페이드 Filter Graph를 정확히 생성함
- 크로스페이드가 곡 길이보다 길면 실패함
- Chapter 시간이 감소하지 않음
- 중간 파일은 WAV로 생성됨

### 11.2 Integration Test

- Mock Suno MCP로 생성 요청부터 Candidate 저장까지 검증함
- Callback 수신 후 다운로드 Job이 생성되는지 검증함
- WAV 다운로드 후 FFprobe 메타데이터가 저장되는지 검증함
- Voice 분석 서비스 호출과 결과 저장을 검증함
- FFmpeg Test Audio로 정규화와 Mix를 검증함

### 11.3 End-to-End Test

#### E2E-001 Quick Single

```text
프로젝트 생성
→ Prompt 생성
→ Mock Suno 생성
→ 후보 다운로드
→ 선택
→ WAV 생성
```

#### E2E-002 Theme Collection

```text
12곡 계획 생성
→ 24개 후보 생성
→ 각 Track 1개 선택
→ 정규화
→ Mix
→ Chapter 생성
```

#### E2E-003 Voice Character

```text
Voice Asset 등록
→ 분석
→ Character 승인
→ Persona 연결
→ 생성
→ Voice Consistency 평가
```

#### E2E-004 Failure Recovery

```text
Provider Timeout
→ Retry
→ Worker 재시작
→ Job 복구
→ 완료
```

---

## 12. 인수 기준

### MVP 완료 기준

1. 단발곡 프로젝트를 생성할 수 있음.
2. 테마형 12곡 TrackPlan을 생성하고 수정할 수 있음.
3. 각 곡의 BPM, 보컬, 악기, 에너지, 구조, 감정, 인트로, 아웃트로가 별도로 저장됨.
4. Suno MCP Capability를 조회하고 Recipe 실행 전 검증함.
5. 여러 GenerationJob을 Queue로 실행하고 상태를 표시함.
6. 생성 파일을 로컬에 다운로드하고 SHA-256을 저장함.
7. 후보를 선택하고 Selected Asset을 생성함.
8. Voice Character를 등록하고 Prompt에 반영함.
9. 일반 음원에서 최소 Pitch, 음역, 밝기, 허스키 관련 값을 추출함.
10. FFmpeg로 WAV 정규화와 다곡 크로스페이드를 수행함.
11. 최종 WAV, MP3, Chapter 파일을 생성함.
12. 원본 Request, Response, Prompt, Asset, Log를 재현 가능하게 보관함.

---

## 13. 권장 프로젝트 구조

```text
src/
  MusicFactory.Api/
  MusicFactory.Application/
  MusicFactory.Domain/
  MusicFactory.Infrastructure/
  MusicFactory.Workers/
  MusicFactory.Cli/

services/
  VoiceAnalyzer/
  AudioAnalyzer/

tests/
  MusicFactory.UnitTests/
  MusicFactory.IntegrationTests/
  MusicFactory.EndToEndTests/

tools/
  ffmpeg/
  scripts/

data/
  projects/
  cache/
  logs/
```

---

## 14. 권장 인터페이스

```csharp
public interface IMusicProvider
{
    Task<ProviderCapabilities> GetCapabilitiesAsync(
        CancellationToken cancellationToken);

    Task<GenerationSubmission> SubmitAsync(
        GenerationRequest request,
        CancellationToken cancellationToken);

    Task<GenerationStatus> GetStatusAsync(
        string providerTaskId,
        CancellationToken cancellationToken);
}

public interface IAssetStorage
{
    Task<StoredAsset> SaveAsync(
        Stream stream,
        AssetSaveRequest request,
        CancellationToken cancellationToken);

    Task<Stream> OpenReadAsync(
        string assetId,
        CancellationToken cancellationToken);
}

public interface IAudioProcessRunner
{
    Task<AudioProcessResult> RunFfmpegAsync(
        FfmpegCommand command,
        CancellationToken cancellationToken);
}

public interface IVoiceAnalyzer
{
    Task<VoiceAnalysisResult> AnalyzeAsync(
        string audioAssetPath,
        CancellationToken cancellationToken);
}
```

---

## 15. 개발 우선순위

### Sprint 1

- Domain Model
- Project CRUD
- TrackPlan CRUD
- Local Asset Storage
- SQLite
- 기본 CLI

### Sprint 2

- LLM Theme Bible
- 12곡 TrackPlan
- Prompt Compiler
- Plan Review UI

### Sprint 3

- Suno MCP Adapter
- Capability Registry
- Generation Queue
- Callback 및 Polling
- Candidate 저장

### Sprint 4

- MP3/WAV 다운로드
- FFprobe 분석
- 후보 비교·선택
- 기본 QC

### Sprint 5

- Voice Character
- Voice Asset
- 기본 Pitch·Timbre 분석
- Persona 연결

### Sprint 6

- FFmpeg 2-pass Loudnorm
- Acrossfade Mix
- Chapter 생성
- 최종 출력

### Sprint 7

- Voice Consistency
- Extend
- Replace Section
- Cover
- Remaster

### Sprint 8

- Inspo
- Vocal First
- Instrumental First
- 배포 메타데이터
- 운영 대시보드

---

## 16. 주요 리스크와 대응

| 리스크 | 대응 |
|---|---|
| MCP Action 변경 | Capability Registry와 Adapter |
| 모델 지원 범위 변경 | 실행 시 모델 조회 |
| 외부 URL 만료 | 완료 즉시 다운로드 |
| Voice 일관성 부족 | Persona VOX, 재분석, 사람 검토 |
| 보컬 분리 오류 | Confidence와 품질 등급 |
| 대량 생성 비용 | 후보 수·동시성·예산 제한 |
| 곡 간 유사성 | Track 차별성 규칙과 중복 분석 |
| MP3 반복 인코딩 | 중간 WAV 사용 |
| FFmpeg 긴 명령 | 구간별 Mix 또는 중간 WAV |
| 저작권·음성 권리 | 동의와 생성 증빙 관리 |
| Provider 장애 | 재시도, Polling, Fallback |
| 대량 저품질 업로드 | 최종 사람 승인 Gate |

---

## 17. 완료 정의

기능은 다음 조건을 모두 만족할 때 완료로 간주함.

- 요구사항에 대응하는 Unit Test가 존재함
- 주요 정상·실패 시나리오가 Integration Test로 검증됨
- 로그와 오류 코드가 정의됨
- API 문서가 갱신됨
- 원본 및 파생 자산의 저장 위치가 확인됨
- 재시작 후 작업 복구가 검증됨
- 같은 입력 설정으로 Mix를 재생성할 수 있음
- 권리와 감사 정보가 누락되지 않음
