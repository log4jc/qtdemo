import ak_demo as ad

def my_function(*kids):
  print("The youngest child is " + kids[2])

my_function("Phoebe", "Jennifer", "Rory")

class Person:
  def __init__(self,name,age):
    self.name = name
    self.age = age

  def print(self):
    print(self.name,self.age)

class Student(Person):
  def __init__(self,name,age):
    self.name = name
    self.age = age
  # def print(self):
  #   print("你好",self.name)

student = Student("Phoebe","18")
student.print()
del student.name
student.name = "Jason"
student.print()

class Vehicle:
  def __init__(self, brand, model):
    self.brand = brand
    self.model = model

  def move(self):
    print("移动!")

class Car(Vehicle):
  pass

class Boat(Vehicle):
  def move(self):
    print("航行!")

class Plane(Vehicle):
  def move(self):
    print("飞行!")

car1 = Car("福特", "野马") #创建 Car 对象
boat1 = Boat("伊比萨", "Touring 20") #创建 Boat 对象
plane1 = Plane("波音", "747") #创建 Plane 对象

for x in (car1, boat1, plane1):
  print(x.brand)
  print(x.model)
  x.move()

x = dir(ad)
print(x)