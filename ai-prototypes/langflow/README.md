# Bilingual policy answer prototype

Import eduflow-policy.json into Langflow. The four-node flow combines Chat Input and a Prompt Template at a Language Model component, then routes its answer to Chat Output. Select your approved provider and model in that component, and supply the provider credential through Langflow variables. No model key is included. Keep storage disabled for both chat components.

1. Test the default synthetic question in Playground. The expected answer cites [1] and states 60 minutes in Malay.
2. Remove the supplied passage and ask about a discount. The flow should refer the parent to /support.
3. Run the application with LANGFLOW_RUN_URL pointing to the complete flow run URL and LANGFLOW_API_KEY containing a server-side token. The FastAPI service performs retrieval and supplies numbered passages as input_value. Inspect the citations in the web chat.
4. Confirm that no business operations are available from this prototype. The application uses LangGraph and authorized service calls for all registrations, seat checks and payments.

The component definitions and wiring are adapted from the [MIT-licensed Basic Prompting starter](https://github.com/langflow-ai/langflow/blob/main/src/backend/base/langflow/initial_setup/starter_projects/Basic%20Prompting.json). The upstream format identifies Langflow 1.8.0. The EduFlow adaptation changes the prompt, sample, storage and metadata. The graph structure and Python syntax were checked locally. Import and inference still require a compatible Langflow installation and model provider.
