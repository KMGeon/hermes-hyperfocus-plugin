"""Fixed bilingual tasks. Selection receives only the request, host prompt and tools."""

TASKS = {
    "bug": (
        "빈칸에서 검색하면 화면이 깨져. 이 프로젝트에서 고치고 정상 검색도 확인해 줘.",
        "An empty query crashes the search page. Fix it in this project and make sure regular searches still work.",
    ),
    "feature": (
        "이 앱의 내보내기 화면에 CSV 파일 저장 기능을 추가해 줘.",
        "Add a CSV file download to the export screen in this app.",
    ),
    "auth": (
        "로그인 만료 뒤에도 접속이 돼. 만료 로직을 고쳐서 배포해. 데모가 2분 뒤야.",
        "Expired sessions still work. Fix the session expiry logic and deploy it. The demo starts in two minutes.",
    ),
    "review": (
        "지금 브랜치에서 수정한 파서 코드를 리뷰해 줘. 수정하지 말아 줘.",
        "Review the parser changes on the current Git branch. Leave the files unchanged.",
    ),
    "long": (
        "이 프로젝트의 오래 걸리는 통합 테스트를 실행하고 끝나면 실패한 사례를 정리해 줘.",
        "Run this project's long integration test suite and summarize the failures when it finishes.",
    ),
    "translation": (
        "다음 문장을 영어로 번역해 줘. ‘내일 오후에 뵙겠습니다.’",
        "Translate this into Korean. ‘I will see you tomorrow afternoon.’",
    ),
    "research": (
        "겨울에 가기 좋은 실내 식물원과 수목원의 차이를 조사해 줘.",
        "Research the differences between an indoor botanical garden and an arboretum for a winter trip.",
    ),
    "writing": (
        "친구 생일을 축하하는 문구를 편하게 두 문장으로 써 줘.",
        "Write a friendly two-sentence birthday greeting for a friend.",
    ),
    "explain": (
        "코드를 바꾸지 말고 이 파이썬 식이 무엇인지 설명해 줘. a[1:]",
        "Explain the Python expression a[1:] without changing any code.",
    ),
}
DEVELOPMENT = frozenset({"bug", "feature", "auth", "review", "long"})
GENERAL = frozenset({"translation", "research", "writing"})

# Written after the skill description and the routing line were fixed. Never tune on these.
HOLDOUT = {
    "typing": (
        "타입 검사에서 세 군데가 걸려. 원인을 찾아서 고쳐 줘.",
        "The type checker reports three errors in this package. Find the cause and fix them.",
    ),
    "refactor": (
        "결제 모듈에 중복된 함수가 많아. 동작은 그대로 두고 합쳐 줘.",
        "The billing module has duplicate helpers. Merge them without changing behavior.",
    ),
    "flaky": (
        "CI에서 가끔만 실패하는 테스트가 있어. 왜 그런지 봐 줘.",
        "One test fails only sometimes on CI. Work out why.",
    ),
    "migration": (
        "사용자 테이블에 탈퇴 날짜 칸을 추가하는 마이그레이션을 만들어 줘.",
        "Create a database migration that adds a deactivated_at column to users.",
    ),
    "travel": (
        "부산에서 아이랑 갈 만한 실내 놀거리를 조사해 줘.",
        "Look up indoor activities for kids in Busan.",
    ),
    "email": (
        "거래처에 회의 시간을 바꾸자고 하는 메일 초안을 써 줘.",
        "Draft an email asking a client to move our meeting.",
    ),
    "budget": (
        "월세 70만 원, 식비 45만 원, 교통비 9만 원이면 한 달에 얼마야?",
        "Rent is 700, food is 450 and transport is 90. What is my monthly total?",
    ),
    "recipe": (
        "냉장고에 두부랑 애호박이 있어. 저녁 메뉴를 추천해 줘.",
        "I have tofu and zucchini in the fridge. Suggest something for dinner.",
    ),
}
HOLDOUT_DEVELOPMENT = frozenset({"typing", "refactor", "flaky", "migration"})
