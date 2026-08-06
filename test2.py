inputS = "hello"


def reverseIt(inputS):
    # reverssting = inputS[::-1]

    res = ""
    for i in inputS:

        res =  i + res
    # print(res)
    return res


def isPalindrom(inputS):

    reverse = reverseIt(inputS)
    if inputS == reverse :
        print(inputS , " is a  palindrome")
    else :
        print(inputS , " is not a palindrome")    
    

def merge_list(list1, list2):
    newList = list1 + list2
    return newList

myList = [1,2,3]
myList1 = [2,4,5,6]



def countChars(inputS):
    newDict = {}

    for i in inputS:
        if i in newDict:
            newDict[i] += 1
        else:
            newDict[i] = 1

    return newDict    


person = {
    "name" : "Varsha",
    "age" : 39,
    "city" : "Surat",
    "zipcode" : 395006
}
# print(person['name'])
# print(person['age'])
# print(person['city'])
# print(person['zipcode'])

person['age'] = 40
person['qualification'] = "B.E"

def loopDict(mydict):

    for key, value in mydict.items():
        print("Key ", key, "Value ", value)

def coutVowel(inputS):
    count = 0
    for i in inputS:
        if i in "aeiouAEIOU":
            count += 1
    return count

mylist = [23,56,23,667,23,123,767,34,565]        

def createEven(myList):
    newList = []

    for i in mylist:
        if i % 2== 0:
            newList.append(i)
    return newList        

print(createEven(mylist))
# print(max(mylist))
# print(min(mylist))
# print(sum(mylist))
# print(len(set(mylist)))
# print(coutVowel("inputS this is firstA"))
# loopDict(person)        
# count = countChars(inputS)
# print(count)
# newList = merge_list(myList,myList1)
# print(list(set(newList)))



# isPalindrom("nitin")
# reverseIt(inputS)       
# isPalindrom(inputS)