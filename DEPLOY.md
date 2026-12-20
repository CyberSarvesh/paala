# Deploying Paala

About 10 minutes.

## 0. Budget alert first

In the AWS console: Billing and Cost Management, Budgets, Create budget, monthly cost, $10.

## 1. Sign in and run the script

```powershell
cd C:\Users\User\OneDrive\Desktop\Paala
```

```powershell
aws login
```

```powershell
powershell -ExecutionPolicy Bypass -File .\deploy.ps1
```

Answer `y` when it shows the list of changes. It ends with `10 of 10 worked` and `DONE`.
If it stops with an error, paste the whole output to Claude.

## 2. Put the website online

Already online at https://main.d3a55xkl9cbkz7.amplifyapp.com. To update it, open the `paala` app in Amplify and drag in the new `paala-web.zip`.
The first time, it was done like this:

1. Open https://ap-south-1.console.aws.amazon.com/amplify/apps
2. **Create new app**, then **Deploy without Git**.
3. Name it `paala`, branch `main`, and drag in `paala-web.zip` from the project folder.
4. Open the address Amplify gives you. Press **Follow his night**, then **11:00 PM: cut the power**.
   It must say "replanned live on AWS", and you should hear Hindi (or press **Hear it in Hindi**).
   Then open **Whole village**, press **Power cut**, then **Reset** and **Power cut** again, a few times. Every press must say "Replanned live on AWS". If it says "This is the saved copy", tell Claude.

5. Open the same address with `/farmer.html` added, on your phone. Check **आज रात** shows a date and a message.
   Then **अभ्यास**, press **सुनिए** (you should hear Hindi), press **बिजली चली गई**, and press **सुनिए** again.
   Press the yellow alarm button, then **अलार्म सुनकर देखिए**: the phone should ring until you press **जाग गए**.

6. Zoom in on both pages. The coloured outlines should sit on the field edges in the photo.
   If the photo is blank or the outlines are shifted, run the script again with `-NoMapKey` added and upload the new zip:
   `powershell -ExecutionPolicy Bypass -File .\deploy.ps1 -NoMapKey`

## 3. Load test (film this)

1. See how many Lambdas your account may run at the same time (new accounts can be low):

```powershell
aws lambda get-account-settings --region ap-south-1 --query AccountLimit.ConcurrentExecutions
```

2. In the AWS console open Lambda, the function with `ApiFunction` in its name, then **Monitor**.
3. Run this with the `API:` address the script printed. If step 1 said less than 50, add ` --at-once 5` at the end:

```powershell
.venv\Scripts\python backend\load_test.py PASTE_THE_API_ADDRESS
```

It cuts the power in 200 simulated villages in about 25 seconds and checks every new plan. Film the terminal, then the
**Concurrent executions** chart (it takes a few minutes to update).

`HTTP 5xx` lines usually mean that limit was reached. Keep the result, and paste it to Claude.
Say only the numbers it prints. Paste the output to Claude to put in the README.

## 4. Sign out

```powershell
aws logout
```

## What it creates

A DynamoDB table, a private S3 bucket, a public HTTP API, five Lambda functions, Amazon Polly speech, a Step Functions workflow,
an hourly schedule from 15:00 to 23:00 IST, an Amazon Location map key (it ends up in the public page, and only allows map viewing), and the Amplify site. All are pay-per-use, so light use should cost very little.
The API has no sign-in and is limited to 10 requests a second. Each visitor's power cut is stored for about a day.

The table and bucket are kept if you delete the stack. To remove the rest later:

```powershell
sam delete --stack-name paala
```

The old hello-world stack can go any time:

```powershell
sam delete --stack-name paala-hello
```
