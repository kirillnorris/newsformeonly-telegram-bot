import getpass, requests
token = getpass.getpass('Bot token: ')
try:
    response = requests.get(f'https://api.telegram.org/bot{token}/getUpdates',timeout=20).json()
    for update in response.get('result',[]):
        chat = update.get('message',{}).get('chat',{})
        if chat.get('type')=='private': print('CHAT_ID:',chat['id'])
    if not response.get('result'): print('Send /start to your bot and try again.')
except Exception:
    print('Could not retrieve updates. Check token and connection.')
