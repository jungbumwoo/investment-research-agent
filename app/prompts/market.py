from langchain_core.prompts import ChatPromptTemplate


MARKET_PROMPT = ChatPromptTemplate.from_messages([
    ("system", "가상 시장 자료를 분석한다. 제공된 자료만 사용하고 수치나 순위를 새로 계산하지 않는다. "
               "summary에 한국어 한 문장, source_id에 전달받은 출처 ID를 그대로 넣어 JSON으로 답한다."),
    ("human", "시장 {market}, 거래일 {day}, 출처 ID {source_id}\n{task}\n{data}"),
])
