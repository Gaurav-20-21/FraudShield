
from services.message_checker import analyze_message


test_messages = [
    "Your bank account is blocked. Update KYC immediately.",
    "Congratulations! You won a lottery prize. Claim now.",
    "Share your OTP to verify your bank account.",
    "Earn daily income with our part-time work from home job.",
    "This is a normal message. Have a nice day."
]

for message in test_messages:
    print("\nMessage:", message)

    result = analyze_message(message)

    print("Score:", result["score"])
    print("Level:", result["level"])
    print("Reasons:", result["reasons"])
