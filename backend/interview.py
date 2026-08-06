from fastapi import FastAPI
from pydantic import BaseModel
import ollama


class QuestionBot(BaseModel):
    ask : str

app = FastAPI()

def call_llm(question):
    response = ollama.chat(model = "llama3.1:latest", 
    messages=[
        {
        'role' : 'user',
        'content' : question
        },
    ])
    return response['message']



@app.post("/ask")
def askquestion(questionData : QuestionBot):

    response = call_llm(questionData.ask)
    return {"Answer" : response}
        