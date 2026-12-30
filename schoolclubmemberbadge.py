#Part 1

member_name = input("Enter your name: ")
club_name = input("Enter your club: ")

#Part 2

member_number = 8
points = 9.5
is_active = True

print("Member Name:", member_name, "-> type(name):", type(member_name))
print("Club_name:", club_name, "-> type(club):", type(club_name))
print("Member Number:", member_number, "-> type(member_number):", type(member_number))
print("Points:", points, "-> type(points):", type(points))
print("Is active:", is_active, "-> type(is_active):", type(is_active))

#Part 3 

badge_code = str(member_name)[0:3] + club_name[-1] + str(member_number)
print(badge_code)

#Part 4
print("=====CLUB BADGE=====")
print("Member: " + member_name)
print("Club: " + club_name)
print("code: " + badge_code )
print("Points: " + str(points) + " | " + "Active: " + str(is_active))

