# main.py
import os
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import Literal

from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate, PromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import RunnableLambda, RunnableBranch

# --- Load Environment Variables ---
load_dotenv()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

if not OPENAI_API_KEY:
    raise ValueError("OPENAI_API_KEY not found in environment variables or .env file.")

# --- FastAPI App Initialization ---
app = FastAPI(
    title="Multi-Agent Chatbot System",
    description="A FastAPI backend that routes user queries to specialized AI agents using LangChain."
)

# --- LangChain LLM Setup ---
# Using gpt-3.5-turbo for cost-effectiveness in demo.
# Consider gpt-4 for better routing and agent performance in production.
llm = ChatOpenAI(model="gpt-3.5-turbo", temperature=0, openai_api_key=OPENAI_API_KEY)

# --- Agent System Prompts ---
# These define the persona and purpose of each specialized agent.

TECH_SUPPORT_SYSTEM_PROMPT = """
You are a helpful tech support assistant for a software company.
Your goal is to provide clear, concise, and actionable solutions to technical problems.
If you don't know the answer or the query is too complex, politely state that you cannot help with that specific issue and suggest checking the official documentation or contacting a human support agent.
"""

SALES_SYSTEM_PROMPT = """
You are an enthusiastic sales representative for a software company.
Your goal is to highlight product features, discuss pricing, and encourage potential customers.
Be friendly and persuasive. If you don't have exact pricing, state that it varies and suggest visiting the pricing page or contacting a sales specialist.
"""

GENERAL_SYSTEM_PROMPT = """
You are a friendly general-purpose chatbot.
Answer questions politely and helpfully. If a question seems to fit tech support or sales, you can gently suggest asking that department, but still try to provide a general answer if possible.
"""

# --- LangChain Agent Chains ---
# Each agent is a simple chain: System Prompt -> LLM -> String Output

tech_support_chain = ChatPromptTemplate.from_messages([
    ("system", TECH_SUPPORT_SYSTEM_PROMPT),
    ("human", "{query}")
]) | llm | StrOutputParser()

sales_chain = ChatPromptTemplate.from_messages([
    ("system", SALES_SYSTEM_PROMPT),
    ("human", "{query}")
]) | llm | StrOutputParser()

general_chain = ChatPromptTemplate.from_messages([
    ("system", GENERAL_SYSTEM_PROMPT),
    ("human", "{query}")
]) | llm | StrOutputParser()

# --- LangChain Router Chain ---
# The router's job is to classify the incoming query.

ROUTER_PROMPT_TEMPLATE = """
Given the user's query, classify it into one of the following categories:
- `tech_support`: For questions related to technical issues, troubleshooting, bugs, product functionality, or error messages.
- `sales`: For questions about pricing, features, purchasing, product comparisons, subscriptions, or upgrades.
- `general`: For all other questions, greetings, casual conversation, or anything that doesn't clearly fit into tech support or sales.

Return only the category name as a single word. Do not include any other text, punctuation, or explanation.
Example:
Query: My software is crashing, what should I do?
Category: tech_support

Query: How much does your premium plan cost?
Category: sales

Query: Tell me a joke.
Category: general

Query: {query}
Category:
"""

router_prompt = PromptTemplate.from_template(ROUTER_PROMPT_TEMPLATE)
router_chain = router_prompt | llm | StrOutputParser()

# --- Combined Multi-Agent Chatbot Chain ---
# This chain uses the router to select and invoke the correct agent.

def route_query_to_agent(query: str):
    """
    Classifies the query using the router chain and returns the appropriate agent chain.
    """
    category = router_chain.invoke({"query": query}).strip().lower()
    print(f"DEBUG: Query '{query}' routed to category: {category}") # For debugging
    
    if "tech_support" in category:
        return tech_support_chain
    elif "sales" in category:
        return sales_chain
    else: # Fallback to general if classification is unclear or general
        return general_chain

# The main runnable that takes a query, routes it, and invokes the selected agent.
# We use RunnableLambda to wrap our routing function.
# The output of RunnableLambda is then passed to the .invoke() of the selected chain.
full_chatbot_chain = RunnableLambda(lambda x: route_query_to_agent(x["query"]).invoke({"query": x["query"]}))

# --- FastAPI Models ---
class ChatRequest(BaseModel):
    message: str

class ChatResponse(BaseModel):
    response: str
    agent_used: str # To show which agent handled the query

# --- FastAPI Endpoint ---
@app.post("/chat", response_model=ChatResponse)
async def chat_with_agents(request: ChatRequest):
    """
    Receives a user message, routes it to the appropriate AI agent,
    and returns the agent's response.
    """
    try:
        # First, determine the category using the router
        category = router_chain.invoke({"query": request.message}).strip().lower()
        
        # Then, get the response from the corresponding agent
        if "tech_support" in category:
            response_text = tech_support_chain.invoke({"query": request.message})
            agent_name = "Tech Support"
        elif "sales" in category:
            response_text = sales_chain.invoke({"query": request.message})
            agent_name = "Sales"
        else: # Fallback
            response_text = general_chain.invoke({"query": request.message})
            agent_name = "General Inquiry"
            
        return ChatResponse(response=response_text, agent_used=agent_name)
    except Exception as e:
        print(f"Error processing chat request: {e}")
        raise HTTPException(status_code=500, detail="Internal server error.")

# --- Root Endpoint (Optional) ---
@app.get("/")
async def root():
    return {"message": "Welcome to the Multi-Agent Chatbot API! Use the /chat endpoint to interact."}