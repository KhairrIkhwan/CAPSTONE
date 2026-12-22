# def average(nums):
#     if not nums:
#         return 0
#     total = 0
#     for i in range(1, len(nums)):
#         total += nums[i]
#     return total / len(nums)

def average(nums):
    if not nums:    # Guard clause: prevent ZeroDivisionError if the list is empty
        return 0    
    total = 0       # Initialize an accumulator to hold the running sum        
    for i in range(len(nums)):   # Loop through all indices from 0 up to len(nums) - 1.
        total += nums[i]         # (Fix: range(1, len(nums)) skipped index 0, leaving out the first number)
    return total / len(nums)     # Divide the total sum by the number of elements to get the average

# Example usage
sample = [10, 20, 30, 40]
print("Average:", average(sample))   # Output: 25.0
print("Empty list:", average([]))    # Output: 0

#######################################################
# def binary_search(arr, target):
#     lo, hi = 0, len(arr) - 1
#     while lo < hi:
#         mid = (lo + hi) // 2
#         if arr[mid] == target:
#             return mid
#         if arr[mid] < target:
#             lo = mid + 1
#         else:
#             hi = mid - 1
#     return -1

def binary_search(arr, target):
    lo, hi = 0, len(arr) - 1        # Set inclusive search boundaries covering the full list

                                # Continue searching as long as the range contains at least one element.
    while lo <= hi:             # (Fix: `lo < hi` exited early when lo == hi, skipping the final element)        
        mid = (lo + hi) // 2        # Pick the middle index of the current search range     
        if arr[mid] == target:      # Found the target — return its index
            return mid
        if arr[mid] < target:       # Target is in the right half, so discard mid and everything left of it
            lo = mid + 1
        else:                       # Target is in the left half, so discard mid and everything right of it
            hi = mid - 1
    return -1                       # Search range is empty (lo crossed past hi), so target is not in arr

# Example usage (arr must be sorted in ascending order)
nums = [10, 20, 30, 40, 50]
print("Find 50:", binary_search(nums, 50))
print("Find 10:", binary_search(nums, 10))
print("Find 99:", binary_search(nums, 99))
print("Single [7], find 7:", binary_search([7], 7))
print("Empty [], find 7:", binary_search([], 7))

#######################################################
# def is_sorted(nums):
#     for i in range(len(nums) - 1):
#         if nums[i] > nums[i + 1]:
#             return False
#         else:
#             return True
#     return True

def is_sorted(nums):                    # Loop over every adjacent pair (stops at len(nums) - 2 so i + 1 stays in bounds).                          
    for i in range(len(nums) - 1):      # For empty or 1-element lists, the loop does not run and True is returned.
        if nums[i] > nums[i + 1]:       # Found an out-of-order pair — stop immediately and return False
            return False
    return True                             # (Fix: removed `else: return True` inside the loop so it doesn't exit
                                            # after checking only the first pair.)
                                            # Only return True after every adjacent pair has passed the check

# Example usage
print("[1, 2, 3, 4]:", is_sorted([1, 2, 3, 4]))
print("[1, 3, 2, 4]:", is_sorted([1, 3, 2, 4]))
print("[1, 2, 2, 5]:", is_sorted([1, 2, 2, 5]))
print("[5, 4, 3]:", is_sorted([5, 4, 3]))
print("[7]:", is_sorted([7]))
print("[]:", is_sorted([]))
