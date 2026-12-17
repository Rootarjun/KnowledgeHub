from knowledgehub.rag.service import answer_question

result = answer_question(
    question="What is covered under the comprehensive motor policy?",
    user_id="local_officer",
    role="claims_officer",
    top_k=5,
)

print("Answer:", result["answer"])
print("Retrieved:", len(result["retrieved_chunks"]))
print("Abstained:", result["abstained"])