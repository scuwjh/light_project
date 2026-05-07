from rich.console import Console

import copy


class GetInputUtil():
    def __init__(self):
        self.console = Console()

    def get_input(self):
        while(True):
            self.console.print("**"*20, style="yellow")
            self.console.print("Please input the right user name and the name list.", style="green")
            self.console.print("Note: Please input the full name if exist.", style="green")
            self.console.print("      None is for the case without name.", style="green")
            self.console.print("input \"u {User_Name}\" for the user name", style="green")
            self.console.print("input \"o {Other_Name}\" for the other name", style="green")
            self.console.print("**"*20, style="yellow")
            input_name = input()
            input_words = input_name.split(" ")

            if len(input_words) <= 2:
                self.console.print("Wrong input!!! Press Enter to continue the input.", style="red")
                input()
                continue
            elif input_words[0] not in ["u", "o"]:
                self.console.print("Wrong input!!! Press Enter to continue the input.", style="red")
                input()
                continue
            elif input_words[1] == None:
                return None
            else:
                from_user = True if input_words[0] == "u" else False
                return from_user, " ".join(input_words[1:])

    def _wrong_input_reminder(self):
        self.console.print("Wrong input!!! Press Enter to continue the input.", style="red")
        input()

    def fix_result_dict(self, result_dict):
        origin_result_dict = copy.deepcopy(result_dict)
        key_list = ["age", "year", "month", "day", "name", "other_names", "other_dobs", "popname", "popdob", "clearnames", "cleardobs", "date", "cleardate"]
        dob_key_list = ["year", "month", "day"]
        other_key_list = ["other_names", "other_dobs"]

        self.console.print("**"*20, style="yellow")
        self.console.print("Please input the right user name and the name list.", style="green")
        self.console.print("Note: Please input the full name if exist.", style="green")
        self.console.print("      None is for the case without name.", style="green")
        self.console.print("input \"{key} {item}\" to fix the value of the result_dict[key]", style="green")
        self.console.print("input \"exit\" or \"e\" to end the fixxing process.", style="green")
        self.console.print("**"*20, style="yellow")

        while(True):
            self.console.print("The fixxed result_dict is:", style="green",end="\t")
            self.console.print(result_dict)
            user_input = input()
            input_words = user_input.split(" ")
            if len(input_words) > 1:
                input_key = input_words[0]

                if input_key not in key_list:
                    self._wrong_input_reminder()
                    continue

                elif input_key in dob_key_list:
                    if len(input_words) != 2 or not input_words[1].isdigit():
                        self._wrong_input_reminder()
                        continue
                    else:
                        input_int = int(input_words[1])
                        result_dict["dob"][input_key] = input_int
                        continue

                elif input_key in other_key_list:
                    input_other_word = " ".join(input_words[1:])
                    result_dict[input_key][len(result_dict[input_key])] = input_other_word

                elif input_key == "age":
                    input_age_word = " ".join(input_words[1:])
                    if input_age_word.isdigit():
                        result_dict["age"] = int(input_age_word)
                        continue
                    else:
                        self._wrong_input_reminder()
                        continue

                elif input_key == "name":
                    input_name_word = " ".join(input_words[1:])
                    result_dict["name"] = None if input_name_word == "None" else input_name_word

                elif input_key == "popname" or input_key == "popdob":
                    key_other = "other_names" if input_key == "popname" else "other_dobs"
                    input_pop_key = " ".join(input_words[1:])
                    if not input_pop_key.isdigit():
                        self._wrong_input_reminder()
                        continue
                    elif int(input_pop_key) not in result_dict[key_other]:
                        self._wrong_input_reminder()
                        continue
                    else:
                        input_pop_key = int(input_pop_key)
                        result_dict[key_other].pop(int(input_pop_key))
                        while(True):
                            input_pop_key += 1
                            if input_pop_key not in result_dict[key_other]:
                                break
                            else:
                                result_dict[key_other][input_pop_key - 1] = result_dict[key_other][input_pop_key]
                                result_dict[key_other].pop(input_pop_key)
                elif input_key == "date":
                    input_date_words = input_words[1:]
                    if len(input_date_words) != 3:
                        self._wrong_input_reminder()
                        continue
                    else:
                        if input_date_words[0].isdigit():
                            result_dict["dob"]["year"] = int(input_date_words[0])
                        if input_date_words[1].isdigit():
                            result_dict["dob"]["month"] = int(input_date_words[1])
                        if input_date_words[2].isdigit():
                            result_dict["dob"]["day"] = int(input_date_words[2])
                    
            elif len(input_words) == 1:
                input_word = input_words[0]
                if input_word == "exit":
                    break
                elif input_word == "popname":
                    len_other_list = len(result_dict["other_names"])
                    if len_other_list > 0:
                        result_dict["other_names"].pop(len_other_list - 1)
                    else:
                        self._wrong_input_reminder()
                        continue
                elif input_word == "popdob":
                    len_other_list = len(result_dict["other_dobs"])
                    if len_other_list > 0:
                        result_dict["other_dobs"].pop(len_other_list - 1)
                    else:
                        self._wrong_input_reminder()
                        continue
                elif input_word == "clearnames":
                    result_dict["other_names"] = {}
                elif input_word == "cleardobs":
                    result_dict["other_dobs"] = {}
                elif input_word == "cleardate":
                    result_dict["age"] = None
                    result_dict["dob"]["year"] = None
                    result_dict["dob"]["month"] = None
                    result_dict["dob"]["day"] = None
                else:
                    self._wrong_input_reminder()
            else:
                self._wrong_input_reminder()
                continue
        dob_bad = False
        name_bad = False
        for key in result_dict["dob"]:
            if result_dict["dob"][key] != origin_result_dict["dob"][key]:
                dob_bad = True
        if result_dict["name"] != origin_result_dict["name"]:
            name_bad = True
        if result_dict["other_dobs"] != origin_result_dict["other_dobs"]:
            dob_bad = True
        if result_dict["other_names"] != origin_result_dict["other_names"]:
            name_bad = True

        return dob_bad, name_bad, result_dict
