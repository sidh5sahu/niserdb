# NISER tracker local database

## Description
This project is a database management system designed for CMS Outer Tracker Module Assembly for processing and visualization of data. It uses Flask for the front-end, SQLite3 for the relational database management, and includes a variety of tools for managing workflows, forms, and visual inspections.
- **chromium**-based browser are supported

## Dependencies
- **Python**: 3.10+
- **Flask**: For the web framework
- **SQLAlchemy**: For database interaction
- **WTForms**: For form handling
- **Matplotlib**: For visualization
For more, refer to `requirements.txt`.

## Installation
1. **Clone the Repository:**
   ```bash
   git clone https://gitlab.cern.ch/niser/module-production-db.git
   ```

2. **Navigate to the Project Directory:**
   ```bash
   cd module-production-db
   ```

3. **Set Up the Virtual Environment and install dependencies:**
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   ```

5. **Run the Application:**
   ```bash
   python3 main.py
   ```

## To pull DATABASE data

- see `./scripts/sync_DATABASE.sh --help`

## Key Modules and Scripts
- **`main.py`**: The entry point of the application.
- **`database_table.py`**: Handles database interactions.
- **`forms.py`**: Defines forms for the Flask application.
- **`noise_test.py`**: Noise testing and analysis script.
- **`save_form_database.py`**: Save form data into the database.
- **`process_data.py`**: Data processing utility.

## Contribution
1. Fork the repository.
2. Create a feature branch (`git checkout -b feature/YourFeature`).
3. Commit your changes (`git commit -m 'Add some feature'`).
4. Push to the branch (`git push origin feature/YourFeature`).
5. Open a pull request.

## Contributors
[<img src="https://gitlab.cern.ch/assets/no_avatar-849f9c04a3a0d0cea2424ae97b27447dc64a7dbfae83c036c45b403392f0e8ba.png" width="50" alt="sapradha" title="sapradha">](https://gitlab.cern.ch/sapradha/)
[<img src="https://gitlab.cern.ch/assets/no_avatar-849f9c04a3a0d0cea2424ae97b27447dc64a7dbfae83c036c45b403392f0e8ba.png" width="50" alt="ssnehshu" title="ssnehshu">](https://gitlab.cern.ch/ssnehshu/)
[<img src="https://gitlab.cern.ch/assets/no_avatar-849f9c04a3a0d0cea2424ae97b27447dc64a7dbfae83c036c45b403392f0e8ba.png" width="50" alt="dpandey" title="dpandey">](https://gitlab.cern.ch/dpandey/)
[<img src="https://gitlab.cern.ch/uploads/-/system/user/avatar/23451/avatar.png" width="50" alt="kpal" title="kpal">](https://gitlab.cern.ch/kpal/)
