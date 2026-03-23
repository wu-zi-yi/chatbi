from typing import List

def longestCommonPrefix(strs: List[str]) -> int:
    s0 = strs[0]
    for j, c in enumerate(s0):
        for s in strs:
            if j == len(s) or s[j] != c:
                return s0[:j]
    return s0
def main():
    x = longestCommonPrefix(["flower","flow","flight"])
    print(x)

s = "abc123"
print(s.isalnum())
if __name__ == "__main__":
    main()