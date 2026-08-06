# print("hellow world")

# fruits = ["aple","banaa","orange"]

# fruits.append("sitafal")

# fruits[0] = "kivi"
# #print(fruits)

# tupel1 = ("one", "two", "three")
# #tupel1[0] = "zero"

# #print(tupel1)


# set1 = {"1","2","3","4","1"}
# set1.add("5")
# print(set1)


# dict1 = {
#     "name" : "Varsha",
#     "city" : "ahmedbad"
# }

# print(dict1)
# dict1["age"] = "20"
# dict1["city"] = "Surat"
# print(dict1)


# def greeting(func):
#     def wrapper():
#         print("this is gift")
#         func()
#         print("bye")
#     return wrapper


# @greeting
# def testme():
#     print("hello world new")


# testme()    


# def greeting1(func):
#     def wrapper(message_format):
#         print("this is first")
#         func(message_format)
#         print("this is last")
#     return wrapper

# @greeting1
# def callarg(message_format):
#     print("this is the function message " + message_format)        

# #callarg("spanish")    

# #callarg("Turkish")


# def callable(message_format):
#     def greeting2(func):
#         def wrapper():
#             if(message_format=="spanish"):
#                 print("hola")
#             elif(message_format=="Turkish"):
#                 print("merhaba")
#             func()
#             print("bye")
#         return wrapper
#     return greeting2    
    
# @callable("spanish")
# def callarg():
#     print("this is the function message")    

# @callable("Turkish")
# def callarg1():
#     print("this is the function message1")    


# callarg()
# callarg1()    

# import asyncio
# import asyncio

# async def task1():
#     print("task1 started")
#     await asyncio.sleep(2)
#     print("task 1 end")

# async def task2():
#     print("task2 stated")
#     await asyncio.sleep(5)
#     print("stask 2 end")    

# async def main():
#     await asyncio.gather(task1(), task2())    

# asyncio.run(main())


# def gen():

#     for i in range(1,100,10):
#         yield i



# for num in gen():
#     print(num)
    

# def lambda_handler(event, context):
#     return {"message":"Hello, World!"}    

from fastapi import FastAPI
from pydantic import BaseModel

class LoginRequest(BaseModel):
    username : str
    password : str

app = FastAPI()

@app.post("/login")
def login(data : LoginRequest):

    if data.username == "varsha" and  data.password == "varsha123":
        return {"message" : "Hello you are logged in"}
    else:
        return {"message" : "invalid username and password"}