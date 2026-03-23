s = "A man, a plan, a canal: Panama"
def isPalindrome(s):
    i, j = 0, len(s) - 1

    while i < j:
        if not s[i].isalnum():
            i += 1
        elif not s[j].isalnum():
            j -= 1
        elif s[i].lower() == s[j].lower():
            i += 1
            j -= 1
        else:
            return False

    return True


result = isPalindrome(s)
print(result)