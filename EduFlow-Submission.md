# EduFlow AI
**SHRDC individual final capstone • Khairr Ikhwan • December 2026**

**GitHub repository**  
https://github.com/KhairrIkhwan/CAPSTONE

[Application version reviewed, 10b537d](https://github.com/KhairrIkhwan/CAPSTONE/tree/10b537d5293f557702a9714ddc8c157dda598ddc) • [Verification run 91](https://github.com/KhairrIkhwan/CAPSTONE/actions/runs/50965126748) • [44-second demo](https://github.com/KhairrIkhwan/CAPSTONE/blob/10b537d5293f557702a9714ddc8c157dda598ddc/docs/tuition-demo.webm)

## The problem

At an online tuition centre, staff copy family details from messages into enrolment records. A timetable change can send the same request back through staff and a developer. EduFlow lets parents enrol a child in English or Malay through the web or Telegram. Staff can follow up on exceptions using the same booking reference.

## Assessment guide

| Area | Where to look |
| --- | --- |
| Requirements and decisions | [Implementation report](https://github.com/KhairrIkhwan/CAPSTONE/blob/10b537d5293f557702a9714ddc8c157dda598ddc/docs/capstone.md) and [family and staff guide](https://github.com/KhairrIkhwan/CAPSTONE/blob/10b537d5293f557702a9714ddc8c157dda598ddc/docs/guide.md) |
| Design | [Architecture, data model and booking sequence](https://github.com/KhairrIkhwan/CAPSTONE/blob/10b537d5293f557702a9714ddc8c157dda598ddc/docs/architecture.md) and [source walkthrough](https://github.com/KhairrIkhwan/CAPSTONE/blob/10b537d5293f557702a9714ddc8c157dda598ddc/docs/code-guide.md) |
| GenAI | [Assistant setup](https://github.com/KhairrIkhwan/CAPSTONE/blob/10b537d5293f557702a9714ddc8c157dda598ddc/docs/operations.md) and [offline retrieval evaluation](https://github.com/KhairrIkhwan/CAPSTONE/blob/10b537d5293f557702a9714ddc8c157dda598ddc/api/evaluate.py) |
| Testing | [Acceptance criteria](https://github.com/KhairrIkhwan/CAPSTONE/blob/10b537d5293f557702a9714ddc8c157dda598ddc/docs/acceptance.md) and [performance and security evidence](https://github.com/KhairrIkhwan/CAPSTONE/blob/10b537d5293f557702a9714ddc8c157dda598ddc/docs/portfolio.md) |
| Deployment | [Local Docker Compose deployment](https://github.com/KhairrIkhwan/CAPSTONE/blob/10b537d5293f557702a9714ddc8c157dda598ddc/docs/deployment.md) |
| Presentation | [EduFlow-AI.pptx](EduFlow-AI.pptx) includes seven slides and timed speaker notes. |

## Run the demonstration

On a fresh Windows checkout, start Docker Desktop and run these commands in CMD from the repository root.

```cmd
python setup.py
docker compose up -d --build --wait
docker compose ps
curl -f http://localhost:3001/api/health
```

Use the fictional demo workspace on the same computer. Keep the local environment file private.

1. Open [guest chat](http://localhost:3001/chat). Ask “What is your refund policy?” and expand the published source. The keyless demo uses local search and rules. To evaluate generated answers, configure OpenAI and reindex as described in the operations guide.
2. Sign in as a demo parent. Send “Saya nak daftar Adam, Darjah 5, Matematik dan English, pakej Basic.” Review the weekly timetable and RM120 fee. Confirm within five minutes to reserve seats.
3. Simulate payment. Download the receipt and compare the booking reference with the admin enrolment record.
4. For the optional three-minute renewal test, follow the [Mailpit instructions](https://github.com/KhairrIkhwan/CAPSTONE/blob/10b537d5293f557702a9714ddc8c157dda598ddc/README.md#three-minute-demo-in-windows-cmd) before making a fresh demo payment. Check the portal and the captured email. Recording a renewal preference does not charge the parent.

## Verification and limitations

GitHub Actions run 91 passed 78 backend tests, 3 frontend tests and 14 browser journeys. The separate local benchmark returned 180 successful class-list responses. The 95th percentile latency rose from 18.1 ms at one concurrent request to 195.7 ms at ten. The small synthetic workload leaves the maximum supported load unknown.

LangGraph routes policy questions to published material. The server checks account ownership, price and capacity before accepting a booking. The simulator allows a repeatable local demonstration. A live pilot still requires verification of email delivery, payment integration and child-data handling. Compare staff time and correction rates against manual registration before claiming savings.
