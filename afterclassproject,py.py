#MY PERSONAL GOALS DISPLAY#

# PART 1 
import keyword

#PART 2
person_name = input("Enter your name: ")
goal_name = input("Enter one skill you want to get better at: ")
target_month = input("Enter the month you want to reach it bye:")

#PART 3
daily_minutes = 30

#PART 4
print("\nMy personal Goal plan\n")

#Part 5 
print("Name:", person_name)
print("Goal:", goal_name)
print("Target month:", target_month)
print("Daily practice:", daily_minutes, "minutes")

#PART 6
print("Status: ", end=" ")
print("Not started")
print("Reminder: ", end="-")
print("practice everyday!")

#PART 7
print("\nIn one sentence:")
print(
    person_name,
    "plans to work on",
    goal_name,
    "for",
    daily_minutes,
    "minutes every day until",
    target_month,
)
print("\nWords Python has reserved for itself:\n")
print(keyword.kwlist)
-